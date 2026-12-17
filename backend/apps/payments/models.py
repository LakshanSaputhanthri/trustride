import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TenantScopedModel
from apps.core.uploads import private_upload


def new_order_id() -> str:
    return uuid.uuid4().hex


class Payment(TenantScopedModel):
    """Money in or out for a booking. Amounts are always positive; `kind` gives the
    direction (refunds and deposit refunds are money out)."""

    class Kind(models.TextChoices):
        ADVANCE = "advance", _("Advance")
        BALANCE = "balance", _("Balance")
        DEPOSIT = "deposit", _("Security deposit")
        DEPOSIT_REFUND = "deposit_refund", _("Deposit refund")
        REFUND = "refund", _("Refund")

    class Method(models.TextChoices):
        PAYHERE = "payhere", _("Card / online (PayHere)")
        BANK_SLIP = "bank_slip", _("Bank transfer (slip)")
        CASH = "cash", _("Cash")
        CARD = "card", _("Card at office")
        BANK_TRANSFER = "bank_transfer", _("Bank transfer")

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        REVIEW = "review", _("Waiting for review")
        SUCCEEDED = "succeeded", _("Received")
        FAILED = "failed", _("Failed")
        REJECTED = "rejected", _("Rejected")
        CANCELLED = "cancelled", _("Cancelled")

    booking = models.ForeignKey("bookings.Booking", on_delete=models.CASCADE, related_name="payments")
    kind = models.CharField(max_length=15, choices=Kind.choices)
    method = models.CharField(max_length=15, choices=Method.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    amount_cents = models.PositiveBigIntegerField()

    slip = models.FileField(upload_to=private_upload("payment-slips"), blank=True)
    order_id = models.CharField(max_length=40, unique=True, default=new_order_id, editable=False)
    gateway_ref = models.CharField(max_length=100, blank=True)
    gateway_payload = models.JSONField(default=dict, blank=True)

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True, db_index=True, help_text=_("When the money was received"))
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_kind_display()} {self.amount_cents / 100:.2f} ({self.get_status_display()})"
