from django.urls import reverse
from rest_framework import serializers

from apps.accounts.serializers import PhoneField
from apps.core.serializers import TenantModelSerializer, TenantRelatedField
from apps.fleet.models import Vehicle
from apps.payments.models import Payment

from .models import Booking, BookingSettings

S = Booking.Status


class BookingRequestSerializer(serializers.Serializer):
    """What a customer (or staff) asks for. Used for quotes, drafts and draft edits."""

    vehicle = TenantRelatedField(queryset=Vehicle.objects.all())
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()
    with_driver = serializers.BooleanField(default=False)
    pickup_location = serializers.CharField(max_length=200, required=False, allow_blank=True)
    dropoff_location = serializers.CharField(max_length=200, required=False, allow_blank=True)
    customer_note = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class OfficeBookingSerializer(BookingRequestSerializer):
    customer_phone = PhoneField()
    customer_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    customer_email = serializers.EmailField(required=False, allow_blank=True)
    internal_note = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class PaymentSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    method_display = serializers.CharField(source="get_method_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    has_slip = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = [
            "id", "kind", "kind_display", "method", "method_display", "status", "status_display",
            "amount_cents", "has_slip", "note", "created_at",
        ]

    def get_has_slip(self, obj):
        return bool(obj.slip)


class AdminPaymentSerializer(PaymentSerializer):
    slip_url = serializers.SerializerMethodField()
    recorded_by_name = serializers.SerializerMethodField()
    reviewed_by_name = serializers.SerializerMethodField()

    class Meta(PaymentSerializer.Meta):
        fields = PaymentSerializer.Meta.fields + [
            "slip_url", "gateway_ref", "recorded_by_name", "reviewed_by_name", "reviewed_at",
        ]

    def get_slip_url(self, obj):
        if not obj.slip:
            return None
        request = self.context.get("request")
        path = f"/api/bookings/{obj.booking_id}/payments/{obj.pk}/slip/"
        return request.build_absolute_uri(path) if request else path

    def get_recorded_by_name(self, obj):
        return str(obj.recorded_by) if obj.recorded_by else None

    def get_reviewed_by_name(self, obj):
        return str(obj.reviewed_by) if obj.reviewed_by else None


def vehicle_summary(vehicle, request):
    photo = vehicle.photos.first()
    return {
        "id": vehicle.pk,
        "make": vehicle.make,
        "model": vehicle.model,
        "year": vehicle.year,
        "category": vehicle.category,
        "transmission": vehicle.transmission,
        "seats": vehicle.seats,
        "photo": request.build_absolute_uri(photo.image.url) if photo and request else None,
    }


class _BookingBase(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    grand_total_cents = serializers.IntegerField(read_only=True)
    paid_cents = serializers.SerializerMethodField()
    balance_cents = serializers.SerializerMethodField()
    vehicle = serializers.SerializerMethodField()
    included_km = serializers.SerializerMethodField()

    PRICE_FIELDS = [
        "days", "daily_rate_cents", "km_limit_per_day", "included_km", "extra_km_rate_cents",
        "driver_fee_per_day_cents", "deposit_cents", "rental_cents", "driver_cents", "total_cents",
        "advance_due_cents", "extra_km", "extra_km_cents", "extra_charges_cents", "extra_charges_note",
        "discount_cents", "grand_total_cents", "paid_cents", "balance_cents", "refund_due_cents",
    ]

    def get_paid_cents(self, obj):
        return obj.paid_cents()

    def get_balance_cents(self, obj):
        return obj.balance_cents()

    def get_vehicle(self, obj):
        return vehicle_summary(obj.vehicle, self.context.get("request"))

    def get_included_km(self, obj):
        return obj.km_limit_per_day * obj.days if obj.km_limit_per_day else None


class CustomerBookingSerializer(_BookingBase):
    payments = serializers.SerializerMethodField()
    driver = serializers.SerializerMethodField()
    can_pay = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    can_cancel = serializers.SerializerMethodField()
    review = serializers.SerializerMethodField()
    can_review = serializers.SerializerMethodField()
    draft_expires_at = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            "reference", "status", "status_display", "vehicle", "with_driver", "driver",
            "start_at", "end_at", "pickup_location", "dropoff_location", "customer_note",
            *_BookingBase.PRICE_FIELDS,
            "hold_until", "draft_expires_at", "cancel_requested_at", "refund_due_cents", "payments", "can_pay", "can_edit", "can_cancel", "review", "can_review",
            "created_at",
        ]

    def get_draft_expires_at(self, obj):
        from .services import draft_expires_at

        return draft_expires_at(obj, BookingSettings.for_company(obj.company))

    def get_review(self, obj):
        r = getattr(obj, "review", None)
        return {"rating": r.rating, "comment": r.comment, "reply": r.reply} if r else None

    def get_can_review(self, obj):
        return obj.status == S.COMPLETED and getattr(obj, "review", None) is None

    def get_payments(self, obj):
        return PaymentSerializer(obj.payments.all(), many=True).data

    def get_driver(self, obj):
        if obj.driver and obj.status in (S.CONFIRMED, S.ONGOING):
            return {"name": obj.driver.full_name, "phone": obj.driver.phone}
        return None

    def get_can_pay(self, obj):
        return obj.status in (S.DRAFT, S.PENDING_PAYMENT)

    def get_can_edit(self, obj):
        return obj.status == S.DRAFT

    def get_can_cancel(self, obj):
        from django.utils import timezone

        return obj.status in Booking.CANCELLABLE and obj.start_at > timezone.now() and not obj.cancel_requested_at


class AgreementFileSerializer(serializers.Serializer):
    def to_representation(self, obj):
        request = self.context.get("request")
        path = f"/api/bookings/{obj.booking_id}/agreement/{obj.pk}/file/"
        return {
            "id": obj.pk,
            "name": obj.original_name or obj.file.name.rsplit("/", 1)[-1],
            "url": request.build_absolute_uri(path) if request else path,
            "uploaded_by_name": str(obj.uploaded_by) if obj.uploaded_by else None,
            "created_at": obj.created_at,
        }


class AdminBookingSerializer(_BookingBase):
    customer = serializers.SerializerMethodField()
    agreement_files = serializers.SerializerMethodField()
    driver_name = serializers.SerializerMethodField()
    payments = serializers.SerializerMethodField()
    vehicle_registration = serializers.CharField(source="vehicle.registration_no", read_only=True)
    source_display = serializers.CharField(source="get_source_display", read_only=True)

    class Meta:
        model = Booking
        fields = [
            "id", "reference", "status", "status_display", "source", "source_display",
            "vehicle", "vehicle_registration", "customer", "with_driver", "driver", "driver_name",
            "start_at", "end_at", "pickup_location", "dropoff_location", "customer_note", "internal_note",
            *_BookingBase.PRICE_FIELDS,
            "start_odometer_km", "end_odometer_km", "hold_until", "needs_attention", "attention_note",
            "submitted_at", "confirmed_at", "started_at", "completed_at", "cancelled_at", "cancel_reason",
            "cancel_requested_at", "cancel_request_reason", "refund_due_cents",
            "payments", "agreement_files", "created_at",
        ]

    def get_customer(self, obj):
        c = obj.customer
        return {
            "id": c.pk,
            "name": c.full_name or c.user.full_name,
            "phone": c.user.phone,
            "email": c.email or c.user.email,
            "nic_or_passport": c.nic_or_passport,
            "driving_licence_no": c.driving_licence_no,
        }

    def get_driver_name(self, obj):
        return str(obj.driver) if obj.driver else None

    def get_agreement_files(self, obj):
        return AgreementFileSerializer(obj.agreement_files.all(), many=True, context=self.context).data

    def get_payments(self, obj):
        return AdminPaymentSerializer(obj.payments.all(), many=True, context=self.context).data


class AdminBookingListSerializer(AdminBookingSerializer):
    class Meta(AdminBookingSerializer.Meta):
        fields = [
            "id", "reference", "status", "status_display", "vehicle_registration", "customer",
            "with_driver", "driver_name", "start_at", "end_at", "total_cents", "grand_total_cents",
            "paid_cents", "needs_attention", "cancel_requested_at", "source",
        ]

    def get_customer(self, obj):
        return {"name": obj.customer.full_name or obj.customer.user.full_name, "phone": obj.customer.user.phone}


class BookingNotesSerializer(serializers.ModelSerializer):
    class Meta:
        model = Booking
        fields = ["internal_note", "pickup_location", "dropoff_location", "customer_note"]


class BookingSettingsSerializer(TenantModelSerializer):
    payhere_merchant_secret = serializers.CharField(write_only=True, required=False, allow_blank=True)
    payhere_secret_set = serializers.SerializerMethodField()
    payhere_notify_url = serializers.SerializerMethodField()

    class Meta:
        model = BookingSettings
        exclude = ["id", "company", "created_at", "updated_at"]

    def get_payhere_secret_set(self, obj):
        return bool(obj.payhere_merchant_secret)

    def get_payhere_notify_url(self, obj):
        from django.conf import settings

        return f"{settings.API_PUBLIC_URL}{reverse('payhere-notify')}"

    def update(self, instance, validated_data):
        # An empty secret means "keep the current one"
        if not validated_data.get("payhere_merchant_secret"):
            validated_data.pop("payhere_merchant_secret", None)
        return super().update(instance, validated_data)


class PublicBookingSettingsSerializer(serializers.ModelSerializer):
    payhere_enabled = serializers.BooleanField(source="payhere_ready")

    class Meta:
        model = BookingSettings
        fields = [
            "advance_percent", "min_advance_cents", "payment_hold_minutes", "bank_slip_hold_hours",
            "free_cancellation_hours", "min_lead_hours", "bank_transfer_details", "payhere_enabled",
        ]
