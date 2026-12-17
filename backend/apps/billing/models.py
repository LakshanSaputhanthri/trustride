"""What TrustRide charges each rental company. Managed by the platform in Django admin.

A plan can combine three parts, so every billing model is covered:
  monthly fee + fee per vehicle above the included number + commission on finished trips.
A company can override any part, or be billed manually (lines typed in Django admin)."""

from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.core.uploads import private_upload

PERCENT = [MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))]


class PlatformSettings(TimeStampedModel):
    """Single row: the platform's own details printed on invoices."""

    business_name = models.CharField(max_length=150, default="TrustRide")
    address = models.TextField(blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    registration_no = models.CharField(max_length=50, blank=True)
    tax_label = models.CharField(max_length=30, blank=True, help_text=_("e.g. VAT. Leave empty for no tax."))
    tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0"), validators=PERCENT)
    tax_no = models.CharField(max_length=50, blank=True)
    payment_instructions = models.TextField(blank=True, help_text=_("Bank account details shown on invoices"))
    due_days = models.PositiveSmallIntegerField(default=14)
    invoice_prefix = models.CharField(max_length=10, default="TR")
    auto_issue = models.BooleanField(default=True, help_text=_("Issue monthly invoices automatically on the 1st"))

    class Meta:
        verbose_name = verbose_name_plural = "platform settings"

    def __str__(self):
        return self.business_name

    @classmethod
    def get(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj


class Plan(TimeStampedModel):
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=300, blank=True)
    monthly_fee_cents = models.PositiveBigIntegerField(default=0)
    included_vehicles = models.PositiveIntegerField(default=0, help_text=_("Vehicles covered by the monthly fee"))
    per_vehicle_cents = models.PositiveBigIntegerField(default=0, help_text=_("Per vehicle above the included number"))
    commission_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0"), validators=PERCENT,
        help_text=_("Percentage of finished trip value"),
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["monthly_fee_cents", "name"]

    def __str__(self):
        return self.name


class Subscription(TimeStampedModel):
    class Mode(models.TextChoices):
        PLAN = "plan", _("From plan")
        MANUAL = "manual", _("Manual invoices only")
        FREE = "free", _("Free (no invoices)")

    company = models.OneToOneField("companies.Company", on_delete=models.CASCADE, related_name="subscription")
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.PLAN)
    plan = models.ForeignKey(Plan, null=True, blank=True, on_delete=models.PROTECT, related_name="subscriptions")
    starts_on = models.DateField()
    trial_ends_on = models.DateField(null=True, blank=True, help_text=_("No charges up to and including this day"))
    # Leave empty to use the plan's figure.
    monthly_fee_cents = models.PositiveBigIntegerField(null=True, blank=True)
    included_vehicles = models.PositiveIntegerField(null=True, blank=True)
    per_vehicle_cents = models.PositiveBigIntegerField(null=True, blank=True)
    commission_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=PERCENT)
    notes = models.TextField(blank=True)

    def __str__(self):
        return f"{self.company} – {self.plan or self.get_mode_display()}"

    def terms(self) -> dict:
        p = self.plan

        def pick(field, default):
            own = getattr(self, field)
            if own is not None:
                return own
            return getattr(p, field) if p else default

        return {
            "monthly_fee_cents": pick("monthly_fee_cents", 0),
            "included_vehicles": pick("included_vehicles", 0),
            "per_vehicle_cents": pick("per_vehicle_cents", 0),
            "commission_percent": pick("commission_percent", Decimal("0")),
        }


class Invoice(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        ISSUED = "issued", _("Issued")
        PAID = "paid", _("Paid")
        VOID = "void", _("Cancelled")

    company = models.ForeignKey("companies.Company", on_delete=models.PROTECT, related_name="invoices")
    number = models.CharField(max_length=30, unique=True, null=True, blank=True, help_text=_("Given when issued"))
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    month = models.PositiveSmallIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    issue_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    subtotal_cents = models.BigIntegerField(default=0)
    tax_label = models.CharField(max_length=30, blank=True)
    tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0"))
    tax_cents = models.BigIntegerField(default=0)
    total_cents = models.BigIntegerField(default=0)
    notes = models.TextField(blank=True)
    payment_slip = models.FileField(upload_to=private_upload("billing-slips"), blank=True)
    slip_uploaded_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_ref = models.CharField(max_length=100, blank=True)
    reminded_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "year", "month"], condition=models.Q(year__isnull=False) & ~models.Q(status="void"),
                name="uniq_monthly_invoice",
            )
        ]

    def __str__(self):
        return self.number or f"Draft #{self.pk}"


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1"))
    unit_cents = models.BigIntegerField()
    amount_cents = models.BigIntegerField(editable=False, default=0)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    def save(self, *args, **kwargs):
        from decimal import ROUND_HALF_UP

        self.amount_cents = int((self.quantity * self.unit_cents).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        super().save(*args, **kwargs)


class VehicleCount(models.Model):
    """Billable vehicles a company had at the end of a month, recorded daily so the
    last write of the month is the month-end figure. Invoices use it instead of today's count."""

    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE, related_name="vehicle_counts")
    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    count = models.PositiveIntegerField()
    recorded_on = models.DateField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["company", "year", "month"], name="uniq_vehicle_count_month")]

    def __str__(self):
        return f"{self.company} {self.year}-{self.month:02d}: {self.count}"
