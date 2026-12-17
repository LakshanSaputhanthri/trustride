from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel

slug_validator = RegexValidator(
    r"^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$",
    _("Use 3-40 lowercase letters, numbers or hyphens; no hyphen at the start or end."),
)


def validate_not_reserved(value):
    if value in settings.RESERVED_SUBDOMAINS:
        raise ValidationError(_("This name is reserved."))


class Company(TimeStampedModel):
    """A rental company (tenant). Its public site lives at <slug>.<TENANT_ROOT_DOMAIN>."""

    class Status(models.TextChoices):
        TRIAL = "trial", _("Trial")
        ACTIVE = "active", _("Active")
        SUSPENDED = "suspended", _("Suspended")

    name = models.CharField(max_length=150)
    slug = models.SlugField(
        max_length=40,
        unique=True,
        validators=[slug_validator, validate_not_reserved],
        help_text=_("Subdomain for the company website, e.g. 'abc' for abc.trustride.lk"),
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.TRIAL)
    suspended_at = models.DateTimeField(null=True, blank=True, editable=False)

    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    business_registration_no = models.CharField(max_length=50, blank=True)
    default_language = models.CharField(
        max_length=5, choices=settings.LANGUAGES, default="en"
    )

    class Meta:
        verbose_name_plural = "companies"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        # Every suspension is recorded as a period, so billing can leave those days out
        # even after the company is restored.
        was_suspended = (
            self.pk is not None
            and Company.objects.filter(pk=self.pk, status=self.Status.SUSPENDED).exists()
        )
        now_suspended = self.status == self.Status.SUSPENDED
        now = timezone.now()
        if now_suspended and self.suspended_at is None:
            self.suspended_at = now
        elif not now_suspended:
            self.suspended_at = None
        if kwargs.get("update_fields") is not None and "status" in kwargs["update_fields"]:
            kwargs["update_fields"] = {*kwargs["update_fields"], "suspended_at"}
        super().save(*args, **kwargs)
        if now_suspended and not was_suspended:
            Suspension.objects.create(company=self, started_at=self.suspended_at)
        elif was_suspended and not now_suspended:
            Suspension.objects.filter(company=self, ended_at__isnull=True).update(ended_at=now)

    @property
    def is_operational(self):
        return self.status != self.Status.SUSPENDED


class Suspension(models.Model):
    """A period a company was suspended. ended_at is empty while it lasts."""

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="suspensions")
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.company} {self.started_at:%Y-%m-%d} – {self.ended_at and f'{self.ended_at:%Y-%m-%d}' or '…'}"
