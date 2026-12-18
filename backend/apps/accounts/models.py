import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TenantScopedModel, TimeStampedModel
from apps.core.phone import normalize_phone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, phone, password=None, **extra):
        user = self.model(phone=normalize_phone(phone), **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()  # OTP-only account
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(phone, password, **extra)


class User(AbstractBaseUser, PermissionsMixin, TimeStampedModel):
    """One person, identified by phone number, across all companies.

    - Platform admins: is_staff=True, log into Django admin with phone + password.
    - Company staff and drivers: linked to companies through Membership. They log into the
      admin and driver portals with email + password, both set by the platform admin.
    - Customers: linked to companies through Customer (one per company they book with).
    """

    phone = models.CharField(max_length=20, unique=True, help_text=_("E.164, e.g. +94771234567"))
    email = models.EmailField(blank=True, help_text=_("Staff and drivers log in with this and their password."))
    full_name = models.CharField(max_length=150, blank=True)
    preferred_language = models.CharField(max_length=5, choices=settings.LANGUAGES, default="en")
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False, help_text=_("Platform admin: can open Django admin."))

    objects = UserManager()

    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS = []

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                condition=~models.Q(email=""),
                name="uniq_user_email",
                violation_error_message=_("Another account already uses this email."),
            )
        ]

    def __str__(self):
        return self.full_name or self.phone

    def save(self, *args, **kwargs):
        self.phone = normalize_phone(self.phone)
        self.email = (self.email or "").strip().lower()
        if not self.password:
            self.set_unusable_password()  # OTP-only accounts must never accept a password
        super().save(*args, **kwargs)

    def membership_for(self, company):
        if company is None:
            return None
        return self.memberships.filter(company=company, is_active=True).first()


class Membership(TenantScopedModel):
    """A user's role inside one company."""

    class Role(models.TextChoices):
        OWNER = "owner", _("Owner")
        MANAGER = "manager", _("Manager")
        STAFF = "staff", _("Staff")
        DRIVER = "driver", _("Driver")

    company = models.ForeignKey(
        "companies.Company", on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role.choices)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["company", "user"], name="uniq_membership_company_user")
        ]

    def __str__(self):
        return f"{self.user} @ {self.company} ({self.get_role_display()})"


class Customer(TenantScopedModel):
    """A user's customer profile at one company (created on first login to its website)."""

    company = models.ForeignKey(
        "companies.Company", on_delete=models.CASCADE, related_name="customers"
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="customer_profiles")
    full_name = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)
    nic_or_passport = models.CharField(_("NIC / passport no."), max_length=30, blank=True)
    driving_licence_no = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    is_blocked = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["company", "user"], name="uniq_customer_company_user")
        ]

    def __str__(self):
        return f"{self.full_name or self.user.phone} @ {self.company}"


def _hash_code(phone: str, code: str) -> str:
    msg = f"{phone}:{code}".encode()
    return hmac.new(settings.SECRET_KEY.encode(), msg, hashlib.sha256).hexdigest()


class PhoneOTPQuerySet(models.QuerySet):
    def latest_open(self, phone):
        return (
            self.filter(phone=phone, consumed_at__isnull=True, expires_at__gt=timezone.now())
            .order_by("-created_at")
            .first()
        )


class PhoneOTP(models.Model):
    """A one-time login code. Only an HMAC of the code is stored."""

    phone = models.CharField(max_length=20, db_index=True)
    code_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)

    objects = PhoneOTPQuerySet.as_manager()

    class Meta:
        verbose_name = "phone OTP"

    @classmethod
    def daily_limit_reached(cls, phone) -> bool:
        since = timezone.now() - timedelta(days=1)
        count = cls.objects.filter(phone=phone, created_at__gte=since).count()
        return count >= settings.OTP_MAX_PER_PHONE_PER_DAY

    @classmethod
    def seconds_until_resend(cls, phone) -> int:
        last = cls.objects.filter(phone=phone).order_by("-created_at").first()
        if not last:
            return 0
        ready_at = last.created_at + timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
        return max(0, int((ready_at - timezone.now()).total_seconds()))

    @classmethod
    def issue(cls, phone) -> tuple["PhoneOTP", str]:
        """Create a new code for phone, invalidating earlier open ones. Returns (otp, code)."""
        code = settings.OTP_FIXED_CODE or "".join(secrets.choice("0123456789") for _ in range(settings.OTP_LENGTH))
        now = timezone.now()
        cls.objects.filter(phone=phone, consumed_at__isnull=True).update(consumed_at=now)
        otp = cls.objects.create(
            phone=phone,
            code_hash=_hash_code(phone, code),
            created_at=now,
            expires_at=now + timedelta(seconds=settings.OTP_TTL_SECONDS),
        )
        return otp, code

    def check_code(self, code: str) -> bool:
        """Verify code; counts the attempt and consumes the OTP on success or lockout."""
        self.attempts += 1
        ok = hmac.compare_digest(self.code_hash, _hash_code(self.phone, str(code).strip()))
        if ok or self.attempts >= settings.OTP_MAX_ATTEMPTS:
            self.consumed_at = timezone.now()
        self.save(update_fields=["attempts", "consumed_at"])
        return ok
