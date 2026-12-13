from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.accounts.models import Membership
from apps.accounts.serializers import PhoneField
from apps.bookings.models import Booking
from apps.core.serializers import TenantModelSerializer
from apps.fleet.serializers import check_upload

from .models import DriverLeave, DriverProfile
from .services import create_driver

PROFILE_FIELDS = [
    "nic_no", "licence_no", "licence_classes", "licence_expires_on", "address",
    "emergency_contact_name", "emergency_contact_phone", "employment_type", "joined_on", "notes",
]


def _membership(profile):
    return Membership.objects.filter(company_id=profile.company_id, user_id=profile.user_id).first()


class DriverSerializer(TenantModelSerializer):
    """Office view of a driver. Create with phone + full_name; the person is found or
    created by phone and given the driver role."""

    phone = PhoneField(source="user.phone")
    full_name = serializers.CharField(source="user.full_name", max_length=150)
    is_active = serializers.BooleanField(required=False)
    licence_file = serializers.FileField(required=False, allow_null=True, write_only=True)
    licence_url = serializers.SerializerMethodField()
    licence_status = serializers.SerializerMethodField()
    licence_days_left = serializers.SerializerMethodField()
    upcoming_trips = serializers.SerializerMethodField()
    user_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = DriverProfile
        fields = [
            "id", "user_id", "phone", "full_name", "is_active", *PROFILE_FIELDS,
            "licence_file", "licence_url", "licence_status", "licence_days_left", "upcoming_trips", "created_at",
        ]
        read_only_fields = ["created_at"]

    def validate_licence_file(self, value):
        return check_upload(value)

    def get_licence_url(self, obj):
        if not obj.licence_file:
            return None
        request = self.context.get("request")
        path = f"/api/drivers/{obj.pk}/licence/"
        return request.build_absolute_uri(path) if request else path

    def get_licence_status(self, obj):
        return obj.licence_status()

    def get_licence_days_left(self, obj):
        return obj.licence_days_left()

    def get_upcoming_trips(self, obj):
        return Booking.objects.filter(
            company_id=obj.company_id, driver_id=obj.user_id, blocks_vehicle=True, end_at__gt=timezone.now()
        ).count()

    def to_representation(self, obj):
        data = super().to_representation(obj)
        m = _membership(obj)
        data["is_active"] = bool(m and m.is_active)
        return data

    def create(self, validated_data):
        user_data = validated_data.pop("user")
        validated_data.pop("is_active", None)
        return create_driver(
            self.context["request"].company,
            phone=user_data["phone"],
            full_name=user_data.get("full_name", ""),
            **validated_data,
        )

    def update(self, instance, validated_data):
        user_data = validated_data.pop("user", {})
        if "phone" in user_data and user_data["phone"] != instance.user.phone:
            raise serializers.ValidationError({"phone": _("The phone number can't be changed here.")})
        if "full_name" in user_data:
            instance.user.full_name = user_data["full_name"]
            instance.user.save(update_fields=["full_name"])
        if "is_active" in validated_data:
            Membership.objects.filter(company_id=instance.company_id, user_id=instance.user_id).update(
                is_active=validated_data.pop("is_active")
            )
        if "licence_file" in validated_data and validated_data["licence_file"] is None:
            validated_data["licence_file"] = ""
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        return instance


class DriverLeaveSerializer(TenantModelSerializer):
    driver_name = serializers.SerializerMethodField()

    class Meta:
        model = DriverLeave
        fields = ["id", "driver", "driver_name", "start_date", "end_date", "reason", "created_at"]
        read_only_fields = ["created_at"]

    def get_driver_name(self, obj):
        return obj.driver.full_name or obj.driver.phone


class OwnLeaveSerializer(serializers.ModelSerializer):
    class Meta:
        model = DriverLeave
        fields = ["id", "start_date", "end_date", "reason", "created_at"]
        read_only_fields = ["created_at"]


class DriverTripSerializer(serializers.ModelSerializer):
    """A trip as the driver sees it: what they need on the road, no prices except the
    amount left to collect."""

    status_display = serializers.CharField(source="get_status_display", read_only=True)
    vehicle = serializers.SerializerMethodField()
    customer = serializers.SerializerMethodField()
    included_km = serializers.SerializerMethodField()
    balance_cents = serializers.SerializerMethodField()
    can_start = serializers.SerializerMethodField()
    can_complete = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            "reference", "status", "status_display", "vehicle", "customer", "start_at", "end_at", "days",
            "pickup_location", "dropoff_location", "customer_note", "included_km",
            "start_odometer_km", "end_odometer_km", "balance_cents", "can_start", "can_complete",
        ]

    def get_vehicle(self, obj):
        v = obj.vehicle
        return {"registration_no": v.registration_no, "make": v.make, "model": v.model, "odometer_km": v.current_odometer_km}

    def get_customer(self, obj):
        c = obj.customer
        data = {"name": c.full_name or c.user.full_name}
        if obj.status in (Booking.Status.CONFIRMED, Booking.Status.ONGOING):
            data["phone"] = c.user.phone  # only while the trip is live
        return data

    def get_included_km(self, obj):
        return obj.km_limit_per_day * obj.days if obj.km_limit_per_day else None

    def get_balance_cents(self, obj):
        return obj.balance_cents()

    def get_can_start(self, obj):
        from .views import START_WINDOW

        return obj.status == Booking.Status.CONFIRMED and timezone.now() >= obj.start_at - START_WINDOW

    def get_can_complete(self, obj):
        return obj.status == Booking.Status.ONGOING
