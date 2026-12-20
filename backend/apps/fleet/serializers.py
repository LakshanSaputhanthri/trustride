import os

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.accounts.permissions import ADMIN_ROLES
from apps.core.serializers import TenantModelSerializer

from .models import (
    OdometerReading,
    PartnerAgreement,
    PartnerOwner,
    ServiceRecord,
    Vehicle,
    VehicleDocument,
    VehiclePhoto,
    normalize_registration,
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
DOCUMENT_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def check_upload(file, allowed=DOCUMENT_EXTENSIONS):
    if not file:
        return file
    if file.size > MAX_UPLOAD_BYTES:
        raise serializers.ValidationError(_("File is larger than 10 MB."))
    if os.path.splitext(file.name)[1].lower() not in allowed:
        raise serializers.ValidationError(
            _("Allowed file types: %(types)s") % {"types": ", ".join(sorted(allowed))}
        )
    return file


def file_url(request, path: str):
    return request.build_absolute_uri(path) if request else path


# --- Partners -------------------------------------------------------------------


class PartnerOwnerSerializer(TenantModelSerializer):
    vehicle_count = serializers.SerializerMethodField()

    class Meta:
        model = PartnerOwner
        exclude = ["company"]

    def get_vehicle_count(self, obj):
        return obj.agreements.values("vehicle").distinct().count()


AMOUNT_FIELD = {
    PartnerAgreement.PayoutType.PERCENT: "owner_percent",
    PartnerAgreement.PayoutType.FIXED_PER_HIRE: "hire_amount_cents",
    PartnerAgreement.PayoutType.FIXED_MONTHLY: "monthly_amount_cents",
}


def check_payout_terms(attrs, get):
    """The owner's portion: a percentage of each hire, a fixed amount per hire or a
    fixed amount per month. Only the field for the chosen type is kept."""
    payout = get("payout_type")
    if payout not in AMOUNT_FIELD:
        return
    if payout == PartnerAgreement.PayoutType.PERCENT:
        value = get("owner_percent")
        if value is None or not (0 < value <= 100):
            raise serializers.ValidationError({"owner_percent": _("Enter the owner's share between 0 and 100.")})
    elif get(AMOUNT_FIELD[payout]) is None:
        message = (
            _("Enter the amount per hire.")
            if payout == PartnerAgreement.PayoutType.FIXED_PER_HIRE
            else _("Enter the monthly amount.")
        )
        raise serializers.ValidationError({AMOUNT_FIELD[payout]: message})
    for field in AMOUNT_FIELD.values():
        if field != AMOUNT_FIELD[payout]:
            attrs[field] = None


class NewVehicleAgreementSerializer(TenantModelSerializer):
    """The partner and their portion, given while adding a partner-owned vehicle."""

    class Meta:
        model = PartnerAgreement
        fields = ["owner", "payout_type", "owner_percent", "hire_amount_cents", "monthly_amount_cents", "start_date"]

    def validate(self, attrs):
        check_payout_terms(attrs, attrs.get)
        return attrs


class PartnerAgreementSerializer(TenantModelSerializer):
    owner_name = serializers.CharField(source="owner.name", read_only=True)
    vehicle_registration = serializers.CharField(source="vehicle.registration_no", read_only=True)
    document = serializers.FileField(write_only=True, required=False, allow_empty_file=False)
    document_url = serializers.SerializerMethodField()

    class Meta:
        model = PartnerAgreement
        exclude = ["company"]

    def get_document_url(self, obj):
        if not obj.document:
            return None
        return file_url(self.context.get("request"), f"/api/fleet/agreements/{obj.pk}/document/")

    def validate_document(self, value):
        return check_upload(value)

    def validate(self, attrs):
        get = lambda k: attrs.get(k, getattr(self.instance, k, None))  # noqa: E731
        vehicle = get("vehicle")
        if vehicle and vehicle.ownership != Vehicle.Ownership.PARTNER:
            raise serializers.ValidationError(
                {"vehicle": _("Only partner-owned vehicles can have an agreement.")}
            )
        check_payout_terms(attrs, get)
        start, end = get("start_date"), get("end_date")
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": _("End date must be after start date.")})
        if vehicle and start:
            overlapping = PartnerAgreement.objects.filter(vehicle=vehicle)
            if self.instance:
                overlapping = overlapping.exclude(pk=self.instance.pk)
            overlapping = overlapping.filter(start_date__lte=end) if end else overlapping
            overlapping = overlapping.exclude(end_date__lt=start)
            if overlapping.exists():
                raise serializers.ValidationError(
                    _("This vehicle already has an agreement during these dates.")
                )
        return attrs


# --- Vehicles -------------------------------------------------------------------


class VehiclePhotoSerializer(TenantModelSerializer):
    class Meta:
        model = VehiclePhoto
        fields = ["id", "image", "sort_order"]

    def validate_image(self, value):
        return check_upload(value, IMAGE_EXTENSIONS)


RATE_FIELDS = ("driver_option", "daily_rate_cents", "daily_rate_with_driver_cents")


class VehicleSerializer(TenantModelSerializer):
    photos = VehiclePhotoSerializer(many=True, read_only=True)
    agreement = NewVehicleAgreementSerializer(write_only=True, required=False)
    compliance_problems = serializers.SerializerMethodField()
    service_due = serializers.SerializerMethodField()
    current_agreement = serializers.SerializerMethodField()

    class Meta:
        model = Vehicle
        exclude = ["company"]
        read_only_fields = ["created_at", "updated_at"]

    def get_compliance_problems(self, obj):
        return obj.compliance_problems()

    def get_service_due(self, obj):
        return obj.service_due()

    def get_current_agreement(self, obj):
        if obj.ownership != Vehicle.Ownership.PARTNER:
            return None
        agreement = obj.agreement_on()
        if agreement is None:
            return None
        return {
            "id": agreement.pk,
            "owner_id": agreement.owner_id,
            "owner_name": agreement.owner.name,
            "payout_type": agreement.payout_type,
            "owner_percent": agreement.owner_percent,
            "monthly_amount_cents": agreement.monthly_amount_cents,
            "end_date": agreement.end_date,
        }

    def validate_registration_no(self, value):
        value = normalize_registration(value)
        qs = Vehicle.objects.for_company(self.context["request"].company).filter(registration_no=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(_("A vehicle with this registration number exists."))
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if "agreement" in attrs:
            if self.instance:  # later changes go through the vehicle's Agreement tab
                attrs.pop("agreement")
            elif attrs.get("ownership") != Vehicle.Ownership.PARTNER:
                raise serializers.ValidationError({"agreement": _("Only partner-owned vehicles can have an agreement.")})
            else:
                membership = getattr(self.context["request"], "membership", None)
                if membership is None or membership.role not in ADMIN_ROLES:
                    raise serializers.ValidationError(
                        {"agreement": _("Only owners and managers can set a partner's terms.")}
                    )
        current = {f: getattr(self.instance, f) for f in RATE_FIELDS} if self.instance else {}
        v = Vehicle(**{**current, **{f: attrs[f] for f in RATE_FIELDS if f in attrs}})
        if errors := v.rate_errors():
            raise serializers.ValidationError(errors)
        return attrs

    def validate_current_odometer_km(self, value):
        # Set once when the vehicle is added; afterwards it only changes through
        # odometer readings, so the history stays complete.
        if self.instance and value != self.instance.current_odometer_km:
            raise serializers.ValidationError(_("Record a new odometer reading instead."))
        return value


class VehicleListSerializer(VehicleSerializer):
    """Lighter list view: skips the per-row agreement lookup."""

    class Meta(VehicleSerializer.Meta):
        exclude = ["company", "description_en", "description_si"]

    def get_current_agreement(self, obj):
        return None


# --- Documents, services, odometer ------------------------------------------------


class VehicleDocumentSerializer(TenantModelSerializer):
    file = serializers.FileField(write_only=True, required=False, allow_empty_file=False)
    file_url = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    days_left = serializers.SerializerMethodField()
    vehicle_registration = serializers.CharField(source="vehicle.registration_no", read_only=True)

    class Meta:
        model = VehicleDocument
        exclude = ["company"]

    def get_file_url(self, obj):
        if not obj.file:
            return None
        return file_url(self.context.get("request"), f"/api/fleet/documents/{obj.pk}/file/")

    def get_status(self, obj):
        return obj.status()

    def get_days_left(self, obj):
        return obj.days_left()

    def validate_file(self, value):
        return check_upload(value)

    def validate(self, attrs):
        get = lambda k: attrs.get(k, getattr(self.instance, k, None))  # noqa: E731
        if get("doc_type") in VehicleDocument.EXPIRING_TYPES and not get("expires_on"):
            raise serializers.ValidationError({"expires_on": _("This document needs an expiry date.")})
        issued, expires = get("issued_on"), get("expires_on")
        if issued and expires and expires < issued:
            raise serializers.ValidationError({"expires_on": _("Expiry must be after the issue date.")})
        return attrs


class ServiceRecordSerializer(TenantModelSerializer):
    invoice = serializers.FileField(write_only=True, required=False, allow_empty_file=False)
    invoice_url = serializers.SerializerMethodField()
    vehicle_registration = serializers.CharField(source="vehicle.registration_no", read_only=True)

    class Meta:
        model = ServiceRecord
        exclude = ["company"]

    def get_invoice_url(self, obj):
        if not obj.invoice:
            return None
        return file_url(self.context.get("request"), f"/api/fleet/services/{obj.pk}/invoice/")

    def validate_invoice(self, value):
        return check_upload(value)

    def validate(self, attrs):
        get = lambda k: attrs.get(k, getattr(self.instance, k, None))  # noqa: E731
        if self.instance and "vehicle" in attrs and attrs["vehicle"] != self.instance.vehicle:
            raise serializers.ValidationError({"vehicle": _("A service can't be moved to another vehicle.")})
        next_km, odo = get("next_service_km"), get("odometer_km")
        if next_km is not None and odo is not None and next_km <= odo:
            raise serializers.ValidationError(
                {"next_service_km": _("Next service km must be higher than the odometer reading.")}
            )
        next_date, day = get("next_service_date"), get("service_date")
        if next_date and day and next_date <= day:
            raise serializers.ValidationError(
                {"next_service_date": _("Next service date must be after the service date.")}
            )
        return attrs


class OdometerReadingSerializer(TenantModelSerializer):
    recorded_by_name = serializers.CharField(source="recorded_by.__str__", read_only=True, default=None)

    class Meta:
        model = OdometerReading
        exclude = ["company"]
        read_only_fields = ["recorded_by", "created_at", "updated_at"]

    def validate_photo(self, value):
        return check_upload(value, IMAGE_EXTENSIONS)

    def validate_source(self, value):
        # Trip readings come from the booking flow (step 3), services from service records.
        if value in (
            OdometerReading.Source.SERVICE,
            OdometerReading.Source.TRIP_START,
            OdometerReading.Source.TRIP_END,
        ):
            raise serializers.ValidationError(_("This reading type is recorded automatically."))
        return value


# --- Public (company website) ---------------------------------------------------


class PublicVehicleSerializer(serializers.ModelSerializer):
    photos = serializers.SerializerMethodField()

    class Meta:
        model = Vehicle
        fields = [
            "id",
            "make",
            "model",
            "year",
            "category",
            "transmission",
            "fuel_type",
            "seats",
            "has_ac",
            "daily_rate_cents",
            "km_limit_per_day",
            "extra_km_rate_cents",
            "driver_option",
            "daily_rate_with_driver_cents",
            "deposit_cents",
            "description_en",
            "description_si",
            "photos",
        ]

    def get_photos(self, obj):
        request = self.context.get("request")
        return [request.build_absolute_uri(p.image.url) if request else p.image.url for p in obj.photos.all()]
