from rest_framework import serializers

from .models import FeedbackSettings, Review


class ReviewInputSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")


class ReviewSerializer(serializers.ModelSerializer):
    reference = serializers.CharField(source="booking.reference", read_only=True)
    customer_name = serializers.SerializerMethodField()
    customer_phone = serializers.CharField(source="customer.user.phone", read_only=True)
    vehicle = serializers.SerializerMethodField()
    is_positive = serializers.BooleanField(read_only=True)

    class Meta:
        model = Review
        fields = [
            "id", "reference", "customer_name", "customer_phone", "vehicle", "rating", "comment", "status",
            "reply", "display_name", "is_positive", "created_at",
        ]
        read_only_fields = ["rating", "comment", "status", "created_at"]

    def get_customer_name(self, obj):
        return obj.customer.full_name or obj.customer.user.full_name

    def get_vehicle(self, obj):
        v = obj.booking.vehicle
        return f"{v.make} {v.model}"


class PublicReviewSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="display_name")
    vehicle = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ["id", "name", "rating", "comment", "reply", "vehicle", "created_at"]

    def get_vehicle(self, obj):
        v = obj.booking.vehicle
        return f"{v.make} {v.model}"


class FeedbackSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeedbackSettings
        fields = ["auto_publish"]
