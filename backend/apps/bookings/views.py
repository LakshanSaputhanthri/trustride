from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext as _
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotAuthenticated, NotFound, ValidationError
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Customer, Membership, User
from apps.accounts.permissions import ADMIN_ROLES, OFFICE_ROLES, has_company_role
from apps.accounts.serializers import CustomerSerializer
from apps.core.views import ServiceErrors, TenantScopedViewSet, serve_private_file
from apps.fleet.models import Vehicle
from apps.fleet.serializers import check_upload
from apps.payments.models import Payment

from . import services
from .models import Booking, BookingAgreementFile, BookingSettings
from .serializers import (
    AdminBookingListSerializer,
    AdminBookingSerializer,
    BookingNotesSerializer,
    BookingRequestSerializer,
    BookingSettingsSerializer,
    CustomerBookingSerializer,
    OfficeBookingSerializer,
    PublicBookingSettingsSerializer,
)


def _company(request):
    if request.company is None:
        raise NotFound(_("Company not found."))
    return request.company


# --- Public (company website) --------------------------------------------------------


class QuoteView(APIView):
    """Price and availability for a vehicle and dates, before logging in."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        company = _company(request)
        ser = BookingRequestSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        vehicle = d["vehicle"]
        with_driver = d["with_driver"] or vehicle.driver_option == Vehicle.DriverOption.REQUIRED
        bs = BookingSettings.for_company(company)
        problems = {}
        try:
            services.check_request(vehicle, d["start_at"], d["end_at"], with_driver, website=True, bs=bs)
        except Exception as exc:  # ValidationError: report, don't fail the quote
            problems = getattr(exc, "message_dict", {"detail": [str(exc)]})
        available = False
        if d["end_at"] > d["start_at"]:
            services.release_expired_holds(vehicle)
            available = services.is_available(vehicle, d["start_at"], d["end_at"])
        quote = services.make_quote(vehicle, d["start_at"], max(d["end_at"], d["start_at"]), with_driver, bs)
        return Response(
            {
                "quote": quote.as_dict(),
                "with_driver": with_driver,
                "available": available,
                "bookable": available and not problems,
                "problems": {k: v[0] for k, v in problems.items()},
            }
        )


class PublicBookingSettingsView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response(PublicBookingSettingsSerializer(BookingSettings.for_company(_company(request))).data)


class VehicleBusyView(APIView):
    """Taken periods for a vehicle (no customer details), default next 60 days."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, vehicle_id):
        company = _company(request)
        vehicle = get_object_or_404(
            Vehicle.objects.for_company(company), pk=vehicle_id, status=Vehicle.Status.ACTIVE, show_on_website=True
        )
        start = parse_datetime(request.query_params.get("from", "") or "") or timezone.now()
        end = parse_datetime(request.query_params.get("to", "") or "") or start + timedelta(days=60)
        if end - start > timedelta(days=370):
            raise ValidationError({"to": "Range too long."})
        return Response(services.busy_periods(vehicle, start, end))


# --- Customer ------------------------------------------------------------------------


class IsCustomer(BasePermission):
    """Logged-in user with an active customer profile at request.company."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated and request.company):
            return False
        customer = Customer.objects.filter(company=request.company, user=request.user).first()
        if customer is None:
            customer = Customer.objects.create(company=request.company, user=request.user)
        if customer.is_blocked:
            return False
        request.customer = customer
        return True


class CustomerProfileView(APIView):
    permission_classes = [IsCustomer]

    def get(self, request):
        return Response(CustomerSerializer(request.customer).data)

    def patch(self, request):
        ser = CustomerSerializer(request.customer, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)


class CustomerBookingViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """A customer's own bookings with this company, addressed by reference."""

    permission_classes = [IsCustomer]
    serializer_class = CustomerBookingSerializer
    lookup_field = "reference"
    filterset_fields = ["status"]

    def get_queryset(self):
        return (
            Booking.objects.for_company(self.request.company)
            .filter(customer=self.request.customer)
            .select_related("vehicle", "driver", "review")
            .prefetch_related("payments", "vehicle__photos")
            .order_by("-created_at")
        )

    def _out(self, booking, code=status.HTTP_200_OK, **extra):
        booking = self.get_queryset().get(pk=booking.pk)
        return Response({**self.get_serializer(booking).data, **extra}, status=code)

    def create(self, request, *args, **kwargs):
        ser = BookingRequestSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        with ServiceErrors():
            booking = services.create_draft(
                company=request.company, customer=request.customer, source=Booking.Source.WEBSITE,
                created_by=request.user, **ser.validated_data,
            )
        return self._out(booking, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        booking = self.get_object()
        ser = BookingRequestSerializer(data=request.data, partial=True, context={"request": request})
        ser.is_valid(raise_exception=True)
        with ServiceErrors():
            booking = services.update_draft(booking, **ser.validated_data)
        return self._out(booking)

    @action(detail=True, methods=["post"])
    def bank_slip(self, request, reference=None):
        booking = self.get_object()
        slip = request.FILES.get("slip")
        if not slip:
            raise ValidationError({"slip": _("Upload a photo or PDF of the bank slip.")})
        try:
            check_upload(slip)
        except serializers.ValidationError as exc:
            raise ValidationError({"slip": exc.detail}) from exc
        with ServiceErrors():
            services.submit_bank_slip(booking, slip)
        return self._out(booking)

    @action(detail=True, methods=["post"])
    def cancel(self, request, reference=None):
        booking = self.get_object()
        with ServiceErrors():
            booking = services.request_cancel(booking, user=request.user, reason=str(request.data.get("reason", ""))[:300])
        return self._out(booking)

    @action(detail=True, methods=["post"])
    def review(self, request, reference=None):
        from apps.feedback.serializers import ReviewInputSerializer
        from apps.feedback.services import submit_review

        ser = ReviewInputSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        booking = self.get_object()
        submit_review(booking, **ser.validated_data)
        return self._out(booking)


# --- Guests (no login) ---------------------------------------------------------------


class GuestBookingViewSet(CustomerBookingViewSet):
    """A booking opened from its private link (?key=..., sent by SMS and shown to staff):
    view it, upload the bank slip, cancel or review without logging in. Booking itself
    needs a customer login (/my/bookings/)."""

    permission_classes = [AllowAny]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        key = self.request.query_params.get("key", "")
        company = _company(self.request)
        if len(key) < 20:
            return Booking.objects.none()
        return (
            Booking.objects.for_company(company)
            .filter(guest_key=key)
            .select_related("vehicle", "driver", "review", "customer__user")
            .prefetch_related("payments", "vehicle__photos")
        )

    def list(self, request, *args, **kwargs):
        raise NotFound()

    def _out(self, booking, code=status.HTTP_200_OK, **extra):
        booking = (
            Booking.objects.select_related("vehicle", "driver", "review")
            .prefetch_related("payments", "vehicle__photos")
            .get(pk=booking.pk)
        )
        return Response({**self.get_serializer(booking).data, **extra}, status=code)

    def create(self, request, *args, **kwargs):
        raise NotAuthenticated(_("Please log in to book."))

    @action(detail=True, methods=["post"])
    def cancel(self, request, reference=None):
        booking = self.get_object()
        with ServiceErrors():
            booking = services.request_cancel(
                booking, user=booking.customer.user, reason=str(request.data.get("reason", ""))[:300]
            )
        return self._out(booking)


# --- Company staff -------------------------------------------------------------------


class AdminBookingViewSet(TenantScopedViewSet):
    queryset = Booking.objects.select_related("vehicle", "customer__user", "driver").prefetch_related(
        "payments", "vehicle__photos", "agreement_files__uploaded_by"
    )
    http_method_names = ["get", "post", "patch", "head", "options"]  # bookings are never deleted
    filterset_fields = ["status", "vehicle", "driver", "needs_attention", "with_driver", "source"]
    search_fields = ["reference", "customer__user__phone", "customer__full_name", "vehicle__registration_no"]
    ordering_fields = ["start_at", "created_at", "end_at"]

    def get_serializer_class(self):
        if self.action == "list":
            return AdminBookingListSerializer
        if self.action == "partial_update":
            return BookingNotesSerializer
        return AdminBookingSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if start := parse_datetime(p.get("from", "") or ""):
            qs = qs.filter(end_at__gt=start)
        if end := parse_datetime(p.get("to", "") or ""):
            qs = qs.filter(start_at__lt=end)
        if p.get("active") in ("1", "true"):
            qs = qs.filter(status__in=Booking.ACTIVE_STATUSES)
        return qs

    def _out(self, booking, code=status.HTTP_200_OK):
        booking = self.get_queryset().get(pk=booking.pk)
        return Response(AdminBookingSerializer(booking, context={"request": self.request}).data, status=code)

    def create(self, request, *args, **kwargs):
        """Office booking for a walk-in or phone customer (found or created by phone)."""
        ser = OfficeBookingSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        d = dict(ser.validated_data)
        phone = d.pop("customer_phone")
        name = d.pop("customer_name", "")
        email = d.pop("customer_email", "")
        company = self.get_company()
        with transaction.atomic():
            user, _ = User.objects.get_or_create(phone=phone, defaults={"full_name": name, "email": email})
            customer, _ = Customer.objects.get_or_create(
                company=company, user=user, defaults={"full_name": name, "email": email}
            )
            if customer.is_blocked:
                raise ValidationError({"customer_phone": _("This customer is blocked.")})
            with ServiceErrors():
                booking = services.create_draft(
                    company=company, customer=customer, source=Booking.Source.OFFICE, created_by=request.user, **d
                )
        return self._out(booking, status.HTTP_201_CREATED)

    def _driver(self, request):
        driver_id = request.data.get("driver")
        if not driver_id:
            return None
        member = Membership.objects.filter(
            company=self.get_company(), user_id=driver_id, role=Membership.Role.DRIVER, is_active=True
        ).select_related("user").first()
        if member is None:
            raise ValidationError({"driver": _("Choose an active driver of this company.")})
        return member.user

    @action(detail=False, methods=["get"])
    def new_count(self, request):
        """Customer (website) bookings made after `since`, for the sidebar badge.
        Drafts don't count: the customer hasn't sent them yet."""
        since = parse_datetime(request.query_params.get("since", "") or "")
        if since is None:
            raise ValidationError({"since": _("Give a date and time.")})
        qs = Booking.objects.for_company(self.get_company()).filter(source=Booking.Source.WEBSITE, created_at__gt=since)
        qs = qs.exclude(status__in=[Booking.Status.DRAFT, Booking.Status.EXPIRED])
        return Response({"count": qs.count(), "now": timezone.now()})

    @action(detail=True, methods=["post"])
    def hold(self, request, pk=None):
        """Reserve the vehicle while waiting for the customer's advance."""
        with ServiceErrors():
            booking = services.checkout(self.get_object())
        return self._out(booking)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        with ServiceErrors():
            booking = services.approve(self.get_object(), driver=self._driver(request), user=request.user)
        return self._out(booking)

    @action(detail=True, methods=["post"])
    def assign_driver(self, request, pk=None):
        driver = self._driver(request)
        if driver is None:
            raise ValidationError({"driver": _("Choose a driver.")})
        with ServiceErrors():
            booking = services.assign_driver(self.get_object(), driver=driver)
        return self._out(booking)

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        """Start the trip. Photos of the signed agreement may come along ("agreement")."""
        km = _int(request.data, "odometer_km")
        files = _agreement_uploads(request)
        with ServiceErrors(), transaction.atomic():
            booking = services.start_trip(self.get_object(), odometer_km=km, user=request.user)
            if files:
                services.add_agreement_files(booking, files, user=request.user)
        return self._out(booking)

    @action(detail=True, methods=["post"])
    def agreement(self, request, pk=None):
        files = _agreement_uploads(request)
        if not files:
            raise ValidationError({"agreement": _("Choose a photo or PDF of the signed agreement.")})
        with ServiceErrors():
            services.add_agreement_files(self.get_object(), files, user=request.user)
        return self._out(self.get_object())

    @action(detail=True, methods=["get"], url_path=r"agreement/(?P<file_id>\d+)/file")
    def agreement_file(self, request, pk=None, file_id=None):
        item = get_object_or_404(BookingAgreementFile, pk=file_id, booking=self.get_object())
        return serve_private_file(item.file)

    @action(detail=True, methods=["post"], url_path=r"agreement/(?P<file_id>\d+)/remove")
    def remove_agreement(self, request, pk=None, file_id=None):
        booking = self.get_object()
        if booking.status == Booking.Status.COMPLETED and request.membership.role not in ADMIN_ROLES:
            raise ValidationError({"agreement": _("Only owners and managers can remove files from a finished trip.")})
        services.remove_agreement_file(get_object_or_404(BookingAgreementFile, pk=file_id, booking=booking))
        return self._out(self.get_object())

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        d = request.data
        with ServiceErrors():
            booking = services.complete_trip(
                self.get_object(),
                odometer_km=_int(d, "odometer_km"),
                user=request.user,
                extra_charges_cents=_int(d, "extra_charges_cents", 0),
                extra_charges_note=str(d.get("extra_charges_note", ""))[:200],
                discount_cents=_int(d, "discount_cents", 0),
            )
        return self._out(booking)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        with ServiceErrors():
            booking = services.cancel(
                self.get_object(), user=request.user, reason=str(request.data.get("reason", ""))[:300], by_customer=False
            )
        return self._out(booking)

    @action(detail=True, methods=["post"])
    def record_payment(self, request, pk=None):
        d = request.data
        if d.get("kind") not in Payment.Kind.values:
            raise ValidationError({"kind": _("Choose a payment type.")})
        if d.get("kind") == Payment.Kind.REFUND and request.membership.role not in ADMIN_ROLES:
            raise ValidationError({"kind": _("Only owners and managers can record refunds.")})
        with ServiceErrors():
            services.record_payment(
                self.get_object(), kind=d["kind"], method=d.get("method", ""), amount_cents=_int(d, "amount_cents"),
                user=request.user, note=str(d.get("note", ""))[:300],
            )
        return self._out(self.get_object())

    @action(detail=True, methods=["post"], url_path=r"payments/(?P<payment_id>\d+)/review")
    def review_payment(self, request, pk=None, payment_id=None):
        booking = self.get_object()
        payment = get_object_or_404(Payment, pk=payment_id, booking=booking)
        approve = request.data.get("approve") in (True, "true", "1", 1)
        with ServiceErrors():
            services.review_payment(payment, approve=approve, user=request.user, note=str(request.data.get("note", ""))[:300])
        return self._out(booking)

    @action(detail=True, methods=["get"], url_path=r"payments/(?P<payment_id>\d+)/slip")
    def payment_slip(self, request, pk=None, payment_id=None):
        payment = get_object_or_404(Payment, pk=payment_id, booking=self.get_object())
        return serve_private_file(payment.slip)


def _agreement_uploads(request):
    files = request.FILES.getlist("agreement")
    for f in files:
        try:
            check_upload(f)
        except serializers.ValidationError as exc:
            raise ValidationError({"agreement": exc.detail}) from exc
    return files


def _int(data, key, default=None):
    value = data.get(key, default)
    if value is None or value == "":
        if default is not None:
            return default
        raise ValidationError({key: _("This field is required.")})
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError({key: _("Enter a whole number.")}) from exc
    if number < 0:
        raise ValidationError({key: _("Enter a whole number.")})
    return number


class DriversView(APIView):
    """Company drivers, with whether each is free for an optional time range."""

    def get_permissions(self):
        return [has_company_role(*OFFICE_ROLES)()]

    def get(self, request):
        company = request.company
        start = parse_datetime(request.query_params.get("from", "") or "")
        end = parse_datetime(request.query_params.get("to", "") or "")
        exclude = request.query_params.get("exclude_booking")
        members = Membership.objects.filter(
            company=company, role=Membership.Role.DRIVER, is_active=True
        ).select_related("user")
        busy, on_leave = set(), set()
        if start and end:
            from apps.drivers.services import drivers_on_leave

            on_leave = drivers_on_leave(company, start, end)
            qs = Booking.objects.for_company(company).filter(
                blocks_vehicle=True, driver__isnull=False, start_at__lt=end, end_at__gt=start
            )
            if exclude:
                qs = qs.exclude(pk=exclude)
            busy = set(qs.values_list("driver_id", flat=True))
        return Response(
            [
                {
                    "id": m.user_id,
                    "name": m.user.full_name or m.user.phone,
                    "phone": m.user.phone,
                    "available": m.user_id not in busy and m.user_id not in on_leave,
                    "on_leave": m.user_id in on_leave,
                }
                for m in members
            ]
        )


class BookingSettingsView(APIView):
    def get_permissions(self):
        roles = OFFICE_ROLES if self.request.method == "GET" else ADMIN_ROLES
        return [has_company_role(*roles)()]

    def get(self, request):
        return Response(BookingSettingsSerializer(BookingSettings.for_company(request.company)).data)

    def patch(self, request):
        ser = BookingSettingsSerializer(
            BookingSettings.for_company(request.company), data=request.data, partial=True, context={"request": request}
        )
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)
