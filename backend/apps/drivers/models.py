"""Drivers hired by a company. The login and role live in accounts (User + Membership
with role=driver); this app holds the driver's details and unavailable days."""

from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TenantScopedModel
from apps.core.uploads import private_upload


class DriverProfile(TenantScopedModel):
    class Employment(models.TextChoices):
        EMPLOYEE = "employee", _("Employee")
        FREELANCE = "freelance", _("Freelance / per hire")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="driver_profiles")
    nic_no = models.CharField(_("NIC no."), max_length=20, blank=True)
    licence_no = models.CharField(_("Driving licence no."), max_length=30, blank=True)
    licence_classes = models.CharField(_("Licence classes"), max_length=50, blank=True, help_text=_("e.g. B1, B, D1"))
    licence_expires_on = models.DateField(_("Licence expiry"), null=True, blank=True)
    licence_file = models.FileField(upload_to=private_upload("drivers"), blank=True)
    address = models.TextField(blank=True)
    emergency_contact_name = models.CharField(max_length=100, blank=True)
    emergency_contact_phone = models.CharField(max_length=20, blank=True)
    employment_type = models.CharField(max_length=20, choices=Employment.choices, default=Employment.EMPLOYEE)
    joined_on = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["user__full_name", "id"]
        constraints = [models.UniqueConstraint(fields=["company", "user"], name="uniq_driver_profile")]

    def __str__(self):
        return self.user.full_name or self.user.phone

    def licence_days_left(self, today: date | None = None) -> int | None:
        if not self.licence_expires_on:
            return None
        return (self.licence_expires_on - (today or timezone.localdate())).days

    def licence_status(self, today: date | None = None) -> str:
        """missing | expired | expiring (within 30 days) | ok"""
        days = self.licence_days_left(today)
        if days is None:
            return "missing"
        if days < 0:
            return "expired"
        return "expiring" if days <= 30 else "ok"


class DriverLeave(TenantScopedModel):
    """Days a driver can't take trips (leave, sick, personal)."""

    driver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="driver_leaves")
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["start_date", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=F("start_date")), name="leave_end_after_start")
        ]
