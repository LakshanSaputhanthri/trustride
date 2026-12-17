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
        # Billing needs to know when a suspension started, to bill the part of the month before it.
        if self.status == self.Status.SUSPENDED:
            if self.suspended_at is None:
                self.suspended_at = timezone.now()
        else:
            self.suspended_at = None
        if kwargs.get("update_fields") is not None and "status" in kwargs["update_fields"]:
            kwargs["update_fields"] = {*kwargs["update_fields"], "suspended_at"}
        super().save(*args, **kwargs)

    @property
    def is_operational(self):
        return self.status != self.Status.SUSPENDED
