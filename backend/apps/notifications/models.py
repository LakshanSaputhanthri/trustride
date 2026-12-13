from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TenantScopedModel


class Notification(TenantScopedModel):
    """An in-app notification for one user in one company.

    `dedupe_key` makes alerts idempotent: the same key is never created twice for a
    recipient, so scheduled jobs can safely re-run.
    """

    class Level(models.TextChoices):
        INFO = "info", _("Info")
        WARNING = "warning", _("Warning")
        DANGER = "danger", _("Urgent")

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.INFO)
    kind = models.CharField(max_length=50, help_text=_("Machine name, e.g. document_expiring"))
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=300, blank=True, help_text=_("Admin portal path"))
    data = models.JSONField(default=dict, blank=True)
    dedupe_key = models.CharField(max_length=150, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["recipient", "company", "dedupe_key"],
                condition=~models.Q(dedupe_key=""),
                name="uniq_notification_dedupe",
            )
        ]
        indexes = [models.Index(fields=["recipient", "company", "read_at"])]

    def __str__(self):
        return self.title
