from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext as _
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import ADMIN_ROLES, OFFICE_ROLES, has_company_role
from apps.core.views import TenantScopedViewSet, as_drf_error, serve_private_file

from .models import (
    MAX_VEHICLE_PHOTOS,
    OdometerReading,
    PartnerAgreement,
    PartnerOwner,
    ServiceRecord,
    Vehicle,
    VehicleDocument,
    VehiclePhoto,
)
from .serializers import (
    OdometerReadingSerializer,
    PartnerAgreementSerializer,
    PartnerOwnerSerializer,
    PublicVehicleSerializer,
    ServiceRecordSerializer,
    VehicleDocumentSerializer,
    VehicleListSerializer,
    VehiclePhotoSerializer,
    VehicleSerializer,
)
from .services import document_alerts, record_odometer, save_service_record, service_alerts


class VehicleViewSet(TenantScopedViewSet):
    queryset = Vehicle.objects.prefetch_related("photos")
    filterset_fields = ["status", "category", "ownership", "driver_option", "transmission", "fuel_type"]
    search_fields = ["registration_no", "make", "model"]
    ordering_fields = ["registration_no", "daily_rate_cents", "created_at", "current_odometer_km"]

    def get_serializer_class(self):
        return VehicleListSerializer if self.action == "list" else VehicleSerializer

    def perform_create(self, serializer):
        with transaction.atomic():
            initial_km = serializer.validated_data.pop("current_odometer_km", 0)
            agreement = serializer.validated_data.pop("agreement", None)
            vehicle = serializer.save(company=self.get_company(), current_odometer_km=0)
            if agreement:
                PartnerAgreement.objects.create(company=vehicle.company, vehicle=vehicle, **agreement)
            if initial_km:
                record_odometer(vehicle, initial_km, user=self.request.user, note="Initial reading")

    @action(detail=True, methods=["post"], url_path="photos")
    def add_photo(self, request, pk=None):
        vehicle = self.get_object()
        ser = VehiclePhotoSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            # Lock the vehicle so two uploads at once can't both pass the limit.
            Vehicle.objects.select_for_update().get(pk=vehicle.pk)
            if vehicle.photos.count() >= MAX_VEHICLE_PHOTOS:
                raise ValidationError(
                    {"image": _("A vehicle can have up to %(n)s photos. Delete one first.") % {"n": MAX_VEHICLE_PHOTOS}}
                )
            ser.save(company=vehicle.company, vehicle=vehicle)
        return Response(ser.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"photos/(?P<photo_id>\d+)")
    def delete_photo(self, request, pk=None, photo_id=None):
        vehicle = self.get_object()
        photo = VehiclePhoto.objects.filter(vehicle=vehicle, pk=photo_id).first()
        if photo is None:
            raise NotFound()
        photo.image.delete(save=False)
        photo.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PartnerOwnerViewSet(TenantScopedViewSet):
    queryset = PartnerOwner.objects.all()
    serializer_class = PartnerOwnerSerializer
    filterset_fields = ["is_active"]
    search_fields = ["name", "phone", "nic"]


class PartnerAgreementViewSet(TenantScopedViewSet):
    queryset = PartnerAgreement.objects.select_related("owner", "vehicle")
    serializer_class = PartnerAgreementSerializer
    filterset_fields = ["vehicle", "owner", "payout_type"]
    write_roles = ADMIN_ROLES  # money terms: owners and managers only

    def perform_create(self, serializer):
        try:
            super().perform_create(serializer)
        except IntegrityError as exc:  # concurrent overlapping agreement
            raise ValidationError(_overlap_message()) from exc

    def perform_update(self, serializer):
        try:
            serializer.save()
        except IntegrityError as exc:
            raise ValidationError(_overlap_message()) from exc

    @action(detail=True, methods=["get"])
    def document(self, request, pk=None):
        return serve_private_file(self.get_object().document)


def _overlap_message():
    return {"detail": "This vehicle already has an agreement during these dates."}


class VehicleDocumentViewSet(TenantScopedViewSet):
    queryset = VehicleDocument.objects.select_related("vehicle")
    serializer_class = VehicleDocumentSerializer
    filterset_fields = ["vehicle", "doc_type"]
    search_fields = ["reference_no", "provider", "vehicle__registration_no"]
    ordering_fields = ["expires_on", "created_at"]

    def get_queryset(self):
        qs = super().get_queryset()
        today = timezone.localdate()
        state = self.request.query_params.get("status")
        if state == "expired":
            qs = qs.filter(expires_on__lt=today)
        elif state == "expiring":
            horizon = today + timedelta(days=max(settings.DOCUMENT_ALERT_DAYS))
            qs = qs.filter(expires_on__gte=today, expires_on__lte=horizon)
        return qs

    @action(detail=True, methods=["get"])
    def file(self, request, pk=None):
        return serve_private_file(self.get_object().file)


class ServiceRecordViewSet(TenantScopedViewSet):
    queryset = ServiceRecord.objects.select_related("vehicle")
    serializer_class = ServiceRecordSerializer
    filterset_fields = ["vehicle", "service_type"]
    search_fields = ["garage", "description", "vehicle__registration_no"]
    ordering_fields = ["service_date", "cost_cents"]

    def perform_create(self, serializer):
        record = ServiceRecord(company=self.get_company(), **serializer.validated_data)
        try:
            save_service_record(record, user=self.request.user)
        except DjangoValidationError as exc:
            raise as_drf_error(exc) from exc
        serializer.instance = record

    @action(detail=True, methods=["get"])
    def invoice(self, request, pk=None):
        return serve_private_file(self.get_object().invoice)


class OdometerReadingViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Readings are append-only: there is no edit or delete. Mistakes are fixed by
    adding a correction (owners and managers only)."""

    queryset = OdometerReading.objects.select_related("vehicle", "recorded_by")
    serializer_class = OdometerReadingSerializer
    filterset_fields = ["vehicle", "source"]
    ordering_fields = ["recorded_at"]

    def get_permissions(self):
        return [has_company_role(*OFFICE_ROLES)()]

    def get_queryset(self):
        return super().get_queryset().for_company(self.request.company)

    def perform_create(self, serializer):
        data = serializer.validated_data
        if (
            data.get("source") == OdometerReading.Source.CORRECTION
            and self.request.membership.role not in ADMIN_ROLES
        ):
            raise PermissionDenied("Only owners and managers can correct the odometer.")
        try:
            serializer.instance = record_odometer(
                data["vehicle"],
                data["reading_km"],
                source=data.get("source", OdometerReading.Source.MANUAL),
                user=self.request.user,
                note=data.get("note", ""),
                recorded_at=data.get("recorded_at"),
                photo=data.get("photo"),
            )
        except DjangoValidationError as exc:
            raise as_drf_error(exc) from exc


class FleetSummaryView(APIView):
    """Dashboard numbers: vehicles by status, expiring/expired documents, services due."""

    def get_permissions(self):
        return [has_company_role(*OFFICE_ROLES)()]

    def get(self, request):
        company = request.company
        vehicles = Vehicle.objects.for_company(company)
        by_status = {s: 0 for s in Vehicle.Status.values}
        for row in vehicles.values("status").order_by():
            by_status[row["status"]] += 1

        docs = document_alerts(company)
        services = service_alerts(company)
        return Response(
            {
                "vehicles": {"total": sum(by_status.values()), "by_status": by_status},
                "documents": {
                    "expired": sum(1 for a in docs if a.bucket == "expired"),
                    "expiring": sum(1 for a in docs if a.bucket != "expired"),
                    "items": [
                        {
                            "document_id": a.document.pk,
                            "vehicle_id": a.document.vehicle_id,
                            "registration_no": a.document.vehicle.registration_no,
                            "doc_type": a.document.doc_type,
                            "expires_on": a.document.expires_on,
                            "days_left": a.days_left,
                        }
                        for a in docs[:20]
                    ],
                },
                "services": {
                    "overdue": sum(1 for _, d in services if d["status"] == "overdue"),
                    "due_soon": sum(1 for _, d in services if d["status"] == "due_soon"),
                    "items": [
                        {"vehicle_id": v.pk, "registration_no": v.registration_no, **d}
                        for v, d in services[:20]
                    ],
                },
            }
        )


class PublicVehicleViewSet(viewsets.ReadOnlyModelViewSet):
    """Vehicles shown on the company website."""

    serializer_class = PublicVehicleSerializer
    permission_classes = [AllowAny]
    authentication_classes = []
    filterset_fields = ["category", "transmission", "fuel_type", "driver_option"]
    ordering_fields = ["daily_rate_cents", "seats"]

    def get_queryset(self):
        if self.request.company is None:
            raise NotFound("Company not found.")
        return (
            Vehicle.objects.for_company(self.request.company)
            .filter(status=Vehicle.Status.ACTIVE, show_on_website=True)
            .prefetch_related("photos")
        )

    def list(self, request, *args, **kwargs):
        """With `start` and `end` (ISO date-times), only vehicles free to book for the
        whole period: no booking holding it, and its papers valid until the return.
        `driver=1` / `driver=0` keeps only vehicles offered with / without a driver."""
        qs = self.filter_queryset(self.get_queryset())
        driver = request.query_params.get("driver")
        if driver == "1":
            qs = qs.exclude(driver_option=Vehicle.DriverOption.SELF_DRIVE)
        elif driver == "0":
            qs = qs.exclude(driver_option=Vehicle.DriverOption.REQUIRED)
        start, end = request.query_params.get("start"), request.query_params.get("end")
        if start or end:
            start, end = parse_datetime(start or ""), parse_datetime(end or "")
            if start is None or end is None:
                raise ValidationError({"start": _("Give pickup and return as date and time.")})
            if end <= start:
                raise ValidationError({"end": _("Return must be after pickup.")})
            if end - start > timedelta(days=366):
                raise ValidationError({"end": _("Choose a shorter period.")})
            from apps.bookings.models import Booking
            from apps.bookings.services import release_expired_holds

            release_expired_holds()
            taken = Booking.objects.filter(blocks_vehicle=True, start_at__lt=end, end_at__gt=start).values("vehicle_id")
            until = timezone.localdate(end)
            qs = [v for v in qs.exclude(pk__in=taken) if not v.compliance_problems(until=until)]
        page = self.paginate_queryset(qs)
        ser = self.get_serializer(page if page is not None else qs, many=True)
        return self.get_paginated_response(ser.data) if page is not None else Response(ser.data)
