"""Bookings.

Lifecycle (customers pay the advance by bank transfer and upload the slip; there is
no online card payment):
    DRAFT ─bank slip→ PAYMENT_REVIEW ─slip approved─┐
      ↑                  └─ slip rejected ─→ DRAFT    ↓
      │      with driver: PENDING_APPROVAL ─driver assigned→ CONFIRMED
      │      without driver: ────────────────────────────→ CONFIRMED
    Staff can also "hold" a draft (PENDING_PAYMENT) for payment_hold_minutes while they
    wait for the advance; when the hold runs out it goes back to DRAFT.
    CONFIRMED ─handover→ ONGOING ─return→ COMPLETED
    Any state before ONGOING → CANCELLED (unpaid: by the customer; once paid, the
    customer only asks to cancel, which frees the vehicle, and staff cancel it).
    Unpaid website drafts → EXPIRED after draft_expiry_minutes; any draft → EXPIRED
    once its pickup time passes.

Double booking is impossible: while `blocks_vehicle` is true the database refuses any
overlapping booking for the same vehicle (and the same driver).
"""

import secrets

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Func, Q
from django.utils.translation import gettext_lazy as _

from apps.core.models import TenantScopedModel, TimeStampedModel
from apps.core.uploads import private_upload


class BookingSettings(TimeStampedModel):
    """One per company: booking rules and payment setup."""

    company = models.OneToOneField(
        "companies.Company", on_delete=models.CASCADE, related_name="booking_settings"
    )
    advance_percent = models.PositiveSmallIntegerField(
        default=25, validators=[MaxValueValidator(100)], help_text=_("Advance needed to confirm")
    )
    min_advance_cents = models.PositiveBigIntegerField(default=0)
    payment_hold_minutes = models.PositiveSmallIntegerField(
        default=20, help_text=_("How long a vehicle held by the office stays reserved while waiting for the advance")
    )
    bank_slip_hold_hours = models.PositiveSmallIntegerField(
        default=24, help_text=_("How long the vehicle is held while a bank slip is checked")
    )
    draft_expiry_minutes = models.PositiveSmallIntegerField(
        default=5,
        validators=[MinValueValidator(1)],
        help_text=_("A website booking that isn't paid for this long is expired, so it can't hold up the customer's choice"),
    )
    free_cancellation_days = models.PositiveSmallIntegerField(
        default=2, help_text=_("Advance is refundable if cancelled at least this many days before pickup")
    )
    min_lead_hours = models.PositiveSmallIntegerField(
        default=2, help_text=_("Earliest pickup, in hours from now, for website bookings")
    )
    bank_transfer_details = models.TextField(
        blank=True, help_text=_("Account details shown to customers who pay by bank transfer")
    )

    class Meta:
        verbose_name_plural = "booking settings"

    def __str__(self):
        return f"Booking settings: {self.company}"

    @classmethod
    def for_company(cls, company) -> "BookingSettings":
        obj, _ = cls.objects.get_or_create(company=company)
        return obj



class TsTzRange(Func):
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


def new_link_key() -> str:
    return secrets.token_urlsafe(32)


def new_reference() -> str:
    # 8 chars from an alphabet without look-alikes (0/O, 1/I)
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(8))


class Booking(TenantScopedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        PENDING_PAYMENT = "pending_payment", _("Waiting for advance")
        PAYMENT_REVIEW = "payment_review", _("Checking payment")
        PENDING_APPROVAL = "pending_approval", _("Waiting for confirmation")
        CONFIRMED = "confirmed", _("Confirmed")
        ONGOING = "ongoing", _("On trip")
        COMPLETED = "completed", _("Completed")
        CANCELLED = "cancelled", _("Cancelled")
        EXPIRED = "expired", _("Expired")

    class Source(models.TextChoices):
        WEBSITE = "website", _("Website")
        OFFICE = "office", _("Office")

    ACTIVE_STATUSES = (
        Status.PENDING_PAYMENT,
        Status.PAYMENT_REVIEW,
        Status.PENDING_APPROVAL,
        Status.CONFIRMED,
        Status.ONGOING,
    )
    CANCELLABLE = (
        Status.DRAFT,
        Status.PENDING_PAYMENT,
        Status.PAYMENT_REVIEW,
        Status.PENDING_APPROVAL,
        Status.CONFIRMED,
    )

    reference = models.CharField(max_length=12, unique=True, default=new_reference, editable=False)
    # Secret in the customer's private link to this booking. Customers don't log in on
    # the website: this link (sent by SMS) is how they open, pay or cancel a booking.
    guest_key = models.CharField(max_length=64, default=new_link_key, editable=False, db_index=True)
    customer = models.ForeignKey(
        "accounts.Customer", on_delete=models.PROTECT, related_name="bookings"
    )
    vehicle = models.ForeignKey("fleet.Vehicle", on_delete=models.PROTECT, related_name="bookings")
    with_driver = models.BooleanField(default=False)
    driver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="driver_bookings",
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    pickup_location = models.CharField(max_length=200, blank=True)
    dropoff_location = models.CharField(max_length=200, blank=True)
    customer_note = models.TextField(blank=True)
    internal_note = models.TextField(blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.WEBSITE)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    # Price snapshot, copied from the vehicle at checkout so later rate changes don't
    # alter the booking.
    days = models.PositiveIntegerField()
    daily_rate_cents = models.PositiveBigIntegerField()
    km_limit_per_day = models.PositiveIntegerField(null=True, blank=True)
    extra_km_rate_cents = models.PositiveBigIntegerField(default=0)
    driver_fee_per_day_cents = models.PositiveBigIntegerField(default=0)
    deposit_cents = models.PositiveBigIntegerField(default=0)
    rental_cents = models.PositiveBigIntegerField()
    driver_cents = models.PositiveBigIntegerField(default=0)
    total_cents = models.PositiveBigIntegerField()
    advance_due_cents = models.PositiveBigIntegerField()

    # Filled at return
    start_odometer_km = models.PositiveIntegerField(null=True, blank=True)
    end_odometer_km = models.PositiveIntegerField(null=True, blank=True)
    extra_km = models.PositiveIntegerField(default=0)
    extra_km_cents = models.PositiveBigIntegerField(default=0)
    extra_charges_cents = models.PositiveBigIntegerField(default=0)
    extra_charges_note = models.CharField(max_length=200, blank=True)
    discount_cents = models.PositiveBigIntegerField(default=0)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    blocks_vehicle = models.BooleanField(default=False, editable=False)
    hold_until = models.DateTimeField(null=True, blank=True)
    needs_attention = models.BooleanField(
        default=False, help_text=_("Set when something needs staff action, e.g. paid after the hold expired")
    )
    attention_note = models.CharField(max_length=300, blank=True)

    submitted_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    cancel_reason = models.CharField(max_length=300, blank=True)
    # The customer asked to cancel a paid booking. The vehicle is freed at once;
    # staff finish the cancellation (and settle the refund) by hand.
    cancel_requested_at = models.DateTimeField(null=True, blank=True)
    cancel_request_reason = models.CharField(max_length=300, blank=True)
    refund_due_cents = models.PositiveBigIntegerField(default=0)

    class Meta:
        ordering = ["-start_at"]
        indexes = [
            models.Index(fields=["company", "status"]),
            models.Index(fields=["company", "start_at"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(end_at__gt=F("start_at")), name="booking_end_after_start"),
            ExclusionConstraint(
                name="booking_vehicle_no_overlap",
                expressions=[
                    ("vehicle", RangeOperators.EQUAL),
                    (TsTzRange("start_at", "end_at"), RangeOperators.OVERLAPS),
                ],
                condition=Q(blocks_vehicle=True),
            ),
            ExclusionConstraint(
                name="booking_driver_no_overlap",
                expressions=[
                    ("driver", RangeOperators.EQUAL),
                    (TsTzRange("start_at", "end_at"), RangeOperators.OVERLAPS),
                ],
                condition=Q(blocks_vehicle=True, driver__isnull=False),
            ),
        ]

    def __str__(self):
        return f"{self.reference} – {self.vehicle.registration_no}"

    # --- Money -------------------------------------------------------------------
    @property
    def grand_total_cents(self) -> int:
        return max(0, self.total_cents + self.extra_km_cents + self.extra_charges_cents - self.discount_cents)

    def paid_cents(self) -> int:
        """Rental money received (advance + balance − refunds). Deposits are separate."""
        from apps.payments.models import Payment

        totals = {
            row["kind"]: row["s"]
            for row in self.payments.filter(status=Payment.Status.SUCCEEDED)
            .values("kind")
            .annotate(s=models.Sum("amount_cents"))
            .order_by()
        }
        return (
            totals.get(Payment.Kind.ADVANCE, 0)
            + totals.get(Payment.Kind.BALANCE, 0)
            - totals.get(Payment.Kind.REFUND, 0)
        )

    def balance_cents(self) -> int:
        return self.grand_total_cents - self.paid_cents()


MAX_AGREEMENT_FILES = 10


class BookingAgreementFile(TenantScopedModel):
    """A photo or scan of the rental agreement the customer signed at pickup.
    Private: only office staff can open it."""

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="agreement_files")
    file = models.FileField(upload_to=private_upload("rental-agreements"))
    original_name = models.CharField(max_length=200, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self):
        return f"Agreement for {self.booking.reference}"
