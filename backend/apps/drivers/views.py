from datetime import timedelta

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Membership
from apps.accounts.permissions import ADMIN_ROLES, OFFICE_ROLES, has_company_role
from apps.bookings import services as booking_services
from apps.bookings.models import Booking
from apps.bookings.views import _int
from apps.core.views import ServiceErrors, TenantScopedViewSet, serve_private_file
from apps.payments.models import Payment

from .models import DriverLeave, DriverProfile
from .serializers import DriverLeaveSerializer, DriverSerializer, DriverTripSerializer, OwnLeaveSerializer
from .services import add_leave

# A driver may start a trip from this long before the pickup time.
START_WINDOW = timedelta(hours=12)
IsDriver = has_company_role(Membership.Role.DRIVER)


# --- Office ---------------------------------------------------------------------


class DriverViewSet(TenantScopedViewSet):
    queryset = DriverProfile.objects.select_related("user")
    serializer_class = DriverSerializer
    write_roles = ADMIN_ROLES
    search_fields = ["user__full_name", "user__phone", "licence_no", "nic_no"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        active = self.request.query_params.get("active")
        if active in ("1", "true", "0", "false"):
            ids = Membership.objects.filter(
                company=self.request.company, role=Membership.Role.DRIVER, is_active=active in ("1", "true")
            ).values_list("user_id", flat=True)
            qs = qs.filter(user_id__in=ids)
        return qs

    def perform_create(self, serializer):
        serializer.save()

    @action(detail=True, methods=["get"])
    def licence(self, request, pk=None):
        return serve_private_file(self.get_object().licence_file)

    @action(detail=True, methods=["get"])
    def trips(self, request, pk=None):
        profile = self.get_object()
        qs = Booking.objects.for_company(request.company).filter(driver=profile.user).select_related("vehicle", "customer__user")
        scope = request.query_params.get("scope", "upcoming")
        now = timezone.now()
        if scope == "past":
            qs = qs.filter(Q(end_at__lte=now) | Q(status__in=[Booking.Status.COMPLETED, Booking.Status.CANCELLED])).order_by("-start_at")
        else:
            qs = qs.filter(end_at__gt=now, status__in=Booking.ACTIVE_STATUSES).order_by("start_at")
        page = self.paginate_queryset(qs)
        data = DriverTripSerializer(page, many=True).data
        return self.get_paginated_response(data)


class DriverLeaveViewSet(TenantScopedViewSet):
    queryset = DriverLeave.objects.select_related("driver")
    serializer_class = DriverLeaveSerializer
    filterset_fields = ["driver"]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("current") in ("1", "true"):
            qs = qs.filter(end_date__gte=timezone.localdate())
        return qs

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        if not Membership.objects.filter(company=request.company, user=d["driver"], role=Membership.Role.DRIVER).exists():
            raise ValidationError({"driver": _("Choose a driver of this company.")})
        leave = add_leave(
            request.company, driver=d["driver"], start_date=d["start_date"], end_date=d["end_date"],
            reason=d.get("reason", ""), created_by=request.user,
        )
        return Response(self.get_serializer(leave).data, status=status.HTTP_201_CREATED)


# --- Driver portal ------------------------------------------------------------------


class DriverMeView(APIView):
    permission_classes = [IsDriver]

    def get(self, request):
        profile = DriverProfile.objects.for_company(request.company).filter(user=request.user).first()
        today = timezone.localdate()
        return Response(
            {
                "name": request.user.full_name,
                "phone": request.user.phone,
                "licence_no": profile.licence_no if profile else "",
                "licence_classes": profile.licence_classes if profile else "",
                "licence_expires_on": profile.licence_expires_on if profile else None,
                "licence_status": profile.licence_status(today) if profile else "missing",
                "licence_days_left": profile.licence_days_left(today) if profile else None,
                "trips_today": Booking.objects.for_company(request.company)
                .filter(driver=request.user, blocks_vehicle=True, start_at__date__lte=today, end_at__date__gte=today)
                .count(),
            }
        )


class DriverTripViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The driver's own trips (confirmed, on the road, finished)."""

    serializer_class = DriverTripSerializer
    permission_classes = [IsDriver]
    lookup_field = "reference"

    def get_queryset(self):
        qs = (
            Booking.objects.for_company(self.request.company)
            .filter(driver=self.request.user, status__in=[Booking.Status.CONFIRMED, Booking.Status.ONGOING, Booking.Status.COMPLETED])
            .select_related("vehicle", "customer__user")
        )
        if self.action == "list":
            now = timezone.now()
            if self.request.query_params.get("scope") == "past":
                qs = qs.filter(status=Booking.Status.COMPLETED).order_by("-end_at")
            else:
                qs = qs.filter(status__in=[Booking.Status.CONFIRMED, Booking.Status.ONGOING]).order_by("start_at")
                qs = qs.filter(Q(status=Booking.Status.ONGOING) | Q(end_at__gt=now - timedelta(days=1)))
        return qs

    def _out(self, booking):
        return Response(DriverTripSerializer(self.get_queryset().get(pk=booking.pk)).data)

    @action(detail=True, methods=["post"])
    def start(self, request, reference=None):
        booking = self.get_object()
        if booking.status == Booking.Status.CONFIRMED and timezone.now() < booking.start_at - START_WINDOW:
            raise ValidationError({"status": _("This trip can be started from 12 hours before pickup.")})
        with ServiceErrors():
            booking = booking_services.start_trip(booking, odometer_km=_int(request.data, "odometer_km"), user=request.user)
        return self._out(booking)

    @action(detail=True, methods=["post"])
    def complete(self, request, reference=None):
        with ServiceErrors():
            booking = booking_services.complete_trip(
                self.get_object(), odometer_km=_int(request.data, "odometer_km"), user=request.user
            )
        return self._out(booking)

    @action(detail=True, methods=["post"])
    def collect(self, request, reference=None):
        """Cash the driver took from the customer (balance)."""
        booking = self.get_object()
        if booking.status not in (Booking.Status.ONGOING, Booking.Status.COMPLETED):
            raise ValidationError({"status": _("Collect payment during or after the trip.")})
        amount = _int(request.data, "amount_cents")
        if amount > booking.balance_cents():
            raise ValidationError({"amount_cents": _("That's more than the balance due.")})
        with ServiceErrors():
            booking_services.record_payment(
                booking, kind=Payment.Kind.BALANCE, method=Payment.Method.CASH, amount_cents=amount,
                user=request.user, note=_("Collected by driver"),
            )
        return self._out(booking)


class OwnLeaveViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = OwnLeaveSerializer
    permission_classes = [IsDriver]
    pagination_class = None

    def get_queryset(self):
        return DriverLeave.objects.for_company(self.request.company).filter(
            driver=self.request.user, end_date__gte=timezone.localdate()
        )

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        if d["start_date"] < timezone.localdate():
            raise ValidationError({"start_date": _("Choose today or a later date.")})
        leave = add_leave(
            request.company, driver=request.user, start_date=d["start_date"], end_date=d["end_date"],
            reason=d.get("reason", ""), created_by=request.user,
        )
        return Response(self.get_serializer(leave).data, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        if instance.start_date <= timezone.localdate():
            raise ValidationError({"start_date": _("Leave that has started can only be changed by the office.")})
        instance.delete()
