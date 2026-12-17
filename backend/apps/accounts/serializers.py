from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.core.phone import normalize_phone

from .models import Customer, Membership, User


class PhoneField(serializers.CharField):
    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        try:
            return normalize_phone(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc


class OTPRequestSerializer(serializers.Serializer):
    phone = PhoneField()


class OTPVerifySerializer(serializers.Serializer):
    PORTAL_SITE = "site"  # customer on a company website
    PORTAL_STAFF = "staff"  # company admin portal or driver portal

    phone = PhoneField()
    code = serializers.RegexField(r"^\d{4,8}$")
    portal = serializers.ChoiceField(choices=[PORTAL_SITE, PORTAL_STAFF], default=PORTAL_SITE)


class PasswordLoginSerializer(TokenObtainPairSerializer):
    """Phone + password login for staff who set a password. Accepts local phone format."""

    def validate(self, attrs):
        try:
            attrs[self.username_field] = normalize_phone(attrs[self.username_field])
        except DjangoValidationError:
            pass  # let authentication fail with the generic message
        return super().validate(attrs)


class MembershipSerializer(serializers.ModelSerializer):
    company_slug = serializers.CharField(source="company.slug")
    company_name = serializers.CharField(source="company.name")
    suspended = serializers.SerializerMethodField()

    class Meta:
        model = Membership
        fields = ["company_slug", "company_name", "role", "suspended"]

    def get_suspended(self, m) -> bool:
        return not m.company.is_operational


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["full_name", "email", "nic_or_passport", "driving_licence_no", "address"]


class MeSerializer(serializers.ModelSerializer):
    memberships = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "phone", "full_name", "email", "preferred_language", "memberships"]
        read_only_fields = ["id", "phone", "memberships"]

    def get_memberships(self, user):
        # Owners and managers still see a suspended company, so they can reach its billing.
        from django.db.models import Q

        from apps.accounts.permissions import ADMIN_ROLES
        from apps.companies.models import Company

        qs = user.memberships.filter(is_active=True).filter(
            ~Q(company__status=Company.Status.SUSPENDED) | Q(role__in=ADMIN_ROLES)
        )
        return MembershipSerializer(qs.select_related("company"), many=True).data
