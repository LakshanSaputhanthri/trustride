"""Payroll: pay details per company member, daily attendance, monthly runs and payslips.

Money is in cents. A person's pay can combine a monthly salary, a rate per completed
trip and a rate per trip day (drivers), plus fixed allowances. EPF/ETF is switched on
per employee."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TenantScopedModel

PERCENT = [MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))]


class PayrollSettings(TenantScopedModel):
    company = models.OneToOneField("companies.Company", on_delete=models.CASCADE, related_name="payroll_settings")
    epf_employee_rate = models.DecimalField(_("EPF employee %"), max_digits=5, decimal_places=2, default=Decimal("8"), validators=PERCENT)
    epf_employer_rate = models.DecimalField(_("EPF employer %"), max_digits=5, decimal_places=2, default=Decimal("12"), validators=PERCENT)
    etf_rate = models.DecimalField(_("ETF %"), max_digits=5, decimal_places=2, default=Decimal("3"), validators=PERCENT)
    no_pay_divisor = models.PositiveSmallIntegerField(
        _("No-pay divisor"), default=30, validators=[MinValueValidator(1), MaxValueValidator(31)],
        help_text=_("One no-pay day deducts the monthly salary divided by this number."),
    )
    employer_epf_no = models.CharField(_("Employer EPF no."), max_length=30, blank=True)

    class Meta:
        verbose_name_plural = "payroll settings"

    @classmethod
    def for_company(cls, company):
        obj, _created = cls.objects.get_or_create(company=company)
        return obj


class PayProfile(TenantScopedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pay_profiles")
    designation = models.CharField(_("Designation"), max_length=100, blank=True)
    basic_salary_cents = models.PositiveBigIntegerField(_("Monthly salary"), default=0)
    trip_rate_cents = models.PositiveBigIntegerField(_("Pay per completed trip"), default=0)
    day_rate_cents = models.PositiveBigIntegerField(_("Pay per trip day"), default=0)
    epf_etf = models.BooleanField(_("EPF / ETF"), default=False)
    epf_no = models.CharField(_("EPF no."), max_length=30, blank=True)
    bank_name = models.CharField(max_length=100, blank=True)
    bank_branch = models.CharField(max_length=100, blank=True)
    account_name = models.CharField(max_length=100, blank=True)
    account_no = models.CharField(max_length=40, blank=True)
    is_active = models.BooleanField(_("On payroll"), default=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["user__full_name", "id"]
        constraints = [models.UniqueConstraint(fields=["company", "user"], name="uniq_pay_profile")]

    def __str__(self):
        return self.user.full_name or self.user.phone


class PayAllowance(TenantScopedModel):
    """A fixed monthly allowance (e.g. travel, phone, cost of living)."""

    profile = models.ForeignKey(PayProfile, on_delete=models.CASCADE, related_name="allowances")
    name = models.CharField(max_length=100)
    amount_cents = models.PositiveBigIntegerField()
    epf_applicable = models.BooleanField(
        _("Counts for EPF/ETF"), default=False, help_text=_("Tick for allowances that are part of EPF earnings.")
    )

    class Meta:
        ordering = ["id"]


class Attendance(TenantScopedModel):
    class Status(models.TextChoices):
        PRESENT = "present", _("Present")
        HALF_DAY = "half_day", _("Half day")
        ABSENT = "absent", _("Absent (no pay)")
        LEAVE = "leave", _("Leave (paid)")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PRESENT)
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True)
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["date", "id"]
        constraints = [models.UniqueConstraint(fields=["company", "user", "date"], name="uniq_attendance_day")]

    NO_PAY = {Status.ABSENT: Decimal("1"), Status.HALF_DAY: Decimal("0.5")}


class PayrollRun(TenantScopedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        FINALIZED = "finalized", _("Finalized")

    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(12)])
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    finalized_at = models.DateTimeField(null=True, blank=True)
    finalized_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # Rates used, copied from settings when the run is calculated.
    epf_employee_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("8"))
    epf_employer_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("12"))
    etf_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("3"))
    no_pay_divisor = models.PositiveSmallIntegerField(default=30)

    class Meta:
        ordering = ["-year", "-month"]
        constraints = [models.UniqueConstraint(fields=["company", "year", "month"], name="uniq_payroll_month")]

    def __str__(self):
        return f"{self.year}-{self.month:02d}"


class Payslip(TenantScopedModel):
    """One person's pay for a run. Figures are frozen copies so a finalized payslip
    never changes when rates or bookings change later."""

    run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="payslips")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payslips")
    employee_name = models.CharField(max_length=150)
    designation = models.CharField(max_length=100, blank=True)
    epf_no = models.CharField(max_length=30, blank=True)
    bank_name = models.CharField(max_length=100, blank=True)
    account_no = models.CharField(max_length=40, blank=True)

    basic_cents = models.BigIntegerField(default=0)
    no_pay_days = models.DecimalField(max_digits=5, decimal_places=1, default=Decimal("0"))
    no_pay_cents = models.BigIntegerField(default=0)
    trips_count = models.PositiveIntegerField(default=0)
    trip_rate_cents = models.BigIntegerField(default=0)
    trip_pay_cents = models.BigIntegerField(default=0)
    trip_days = models.PositiveIntegerField(default=0)
    day_rate_cents = models.BigIntegerField(default=0)
    day_pay_cents = models.BigIntegerField(default=0)
    allowances = models.JSONField(default=list, blank=True)  # [{name, amount_cents, epf}]
    # Office-entered lines: [{name, amount_cents, kind: earning|deduction, epf}]
    adjustments = models.JSONField(default=list, blank=True)

    epf_etf = models.BooleanField(default=False)
    gross_cents = models.BigIntegerField(default=0)
    epf_base_cents = models.BigIntegerField(default=0)
    epf_employee_cents = models.BigIntegerField(default=0)
    epf_employer_cents = models.BigIntegerField(default=0)
    etf_cents = models.BigIntegerField(default=0)
    deductions_cents = models.BigIntegerField(default=0)
    net_cents = models.BigIntegerField(default=0)

    paid_at = models.DateTimeField(null=True, blank=True)
    paid_method = models.CharField(max_length=20, blank=True)
    paid_ref = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["employee_name", "id"]
        constraints = [models.UniqueConstraint(fields=["run", "user"], name="uniq_payslip_per_run")]
