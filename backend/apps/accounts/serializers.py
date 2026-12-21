from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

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


class EmailLoginSerializer(serializers.Serializer):
    """Admin and driver portal login."""

    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)

    def validate_email(self, value):
        return value.strip().lower()


def _check_new_password(value, user=None):
    try:
        validate_password(value, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(exc.messages) from exc
    return value


class CustomerSignupSerializer(serializers.Serializer):
    """Customer sign-up on a company website. The mobile is checked once with an SMS code
    (from /auth/otp/request/), so nobody can claim someone else's number and its bookings."""

    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    phone = PhoneField()
    code = serializers.RegexField(r"^\d{4,8}$")
    password = serializers.CharField(trim_whitespace=False)

    def validate_full_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError(_("Please enter your name."))
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(_("An account with this email already exists. Please log in."))
        return value

    def validate_password(self, value):
        return _check_new_password(value)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(trim_whitespace=False)


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False)

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError(_("Your current password is not correct."))
        return value

    def validate_new_password(self, value):
        return _check_new_password(value, self.context["request"].user)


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

    def validate_email(self, value):
        value = (value or "").strip().lower()
        others = User.objects.filter(email__iexact=value)
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        if value and others.exists():
            raise serializers.ValidationError(_("Another account already uses this email."))
        return value

    def get_memberships(self, user):
        # Owners and managers still see a suspended company, so they can reach its billing.
        from django.db.models import Q

        from apps.accounts.permissions import ADMIN_ROLES
        from apps.companies.models import Company

        qs = user.memberships.filter(is_active=True).filter(
            ~Q(company__status=Company.Status.SUSPENDED) | Q(role__in=ADMIN_ROLES)
        )
        return MembershipSerializer(qs.select_related("company"), many=True).data
