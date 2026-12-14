import calendar
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

from apps.accounts.models import Membership
from apps.bookings.models import Booking
from apps.notifications.services import notify

from .models import Attendance, PayProfile, PayrollRun, PayrollSettings, Payslip


def _round(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def pct(amount: int, rate: Decimal) -> int:
    return _round(Decimal(amount) * rate / Decimal(100))


def month_bounds(year: int, month: int) -> tuple[date, date, datetime, datetime]:
    first = date(year, month, 1)
    last = date(year, month, calendar.monthrange(year, month)[1])
    tz = timezone.get_current_timezone()
    return first, last, datetime.combine(first, time.min, tz), datetime.combine(last + timedelta(days=1), time.min, tz)


def no_pay_days(company, user, first: date, last: date) -> Decimal:
    days = Decimal("0")
    for status in Attendance.objects.for_company(company).filter(
        user=user, date__range=(first, last), status__in=list(Attendance.NO_PAY)
    ).values_list("status", flat=True):
        days += Attendance.NO_PAY[status]
    return days


def trip_totals(company, user, start: datetime, end: datetime) -> tuple[int, int]:
    """Completed trips the person drove that finished in the period: (count, days)."""
    agg = Booking.objects.for_company(company).filter(
        driver=user, status=Booking.Status.COMPLETED, completed_at__gte=start, completed_at__lt=end
    ).aggregate(n=Count("id"), days=Sum("days"))
    return agg["n"] or 0, agg["days"] or 0


def compute(slip: Payslip, run: PayrollRun) -> Payslip:
    """Work out the totals of a payslip from its lines and the run's rates."""
    basic = slip.basic_cents - slip.no_pay_cents
    allowance_total = sum(a["amount_cents"] for a in slip.allowances)
    extra_earn = [a for a in slip.adjustments if a.get("kind") == "earning"]
    extra_deduct = [a for a in slip.adjustments if a.get("kind") == "deduction"]
    slip.gross_cents = (
        basic + slip.trip_pay_cents + slip.day_pay_cents + allowance_total + sum(a["amount_cents"] for a in extra_earn)
    )
    if slip.epf_etf:
        slip.epf_base_cents = (
            basic
            + slip.trip_pay_cents
            + slip.day_pay_cents
            + sum(a["amount_cents"] for a in slip.allowances if a.get("epf"))
            + sum(a["amount_cents"] for a in extra_earn if a.get("epf"))
        )
        slip.epf_employee_cents = pct(slip.epf_base_cents, run.epf_employee_rate)
        slip.epf_employer_cents = pct(slip.epf_base_cents, run.epf_employer_rate)
        slip.etf_cents = pct(slip.epf_base_cents, run.etf_rate)
    else:
        slip.epf_base_cents = slip.epf_employee_cents = slip.epf_employer_cents = slip.etf_cents = 0
    slip.deductions_cents = slip.epf_employee_cents + sum(a["amount_cents"] for a in extra_deduct)
    slip.net_cents = slip.gross_cents - slip.deductions_cents
    return slip


def _fill_from_profile(slip: Payslip, profile: PayProfile, run: PayrollRun):
    first, last, start, end = month_bounds(run.year, run.month)
    user = profile.user
    slip.employee_name = user.full_name or user.phone
    slip.designation = profile.designation
    slip.epf_no = profile.epf_no
    slip.bank_name = profile.bank_name
    slip.account_no = profile.account_no
    slip.epf_etf = profile.epf_etf
    slip.basic_cents = profile.basic_salary_cents
    slip.no_pay_days = no_pay_days(run.company, user, first, last) if profile.basic_salary_cents else Decimal("0")
    slip.no_pay_cents = min(
        slip.basic_cents, _round(Decimal(profile.basic_salary_cents) * slip.no_pay_days / Decimal(run.no_pay_divisor))
    )
    slip.trips_count, slip.trip_days = trip_totals(run.company, user, start, end)
    slip.trip_rate_cents = profile.trip_rate_cents
    slip.day_rate_cents = profile.day_rate_cents
    slip.trip_pay_cents = slip.trips_count * profile.trip_rate_cents
    slip.day_pay_cents = slip.trip_days * profile.day_rate_cents
    slip.allowances = [
        {"name": a.name, "amount_cents": a.amount_cents, "epf": a.epf_applicable} for a in profile.allowances.all()
    ]


def _expect_draft(run: PayrollRun):
    if run.status != PayrollRun.Status.DRAFT:
        raise ValidationError({"status": _("This payroll is finalized and can't be changed.")})


def _copy_rates(run: PayrollRun):
    ps = PayrollSettings.for_company(run.company)
    run.epf_employee_rate = ps.epf_employee_rate
    run.epf_employer_rate = ps.epf_employer_rate
    run.etf_rate = ps.etf_rate
    run.no_pay_divisor = ps.no_pay_divisor


def _active_profiles(company):
    members = Membership.objects.filter(company=company, is_active=True).values_list("user_id", flat=True)
    return (
        PayProfile.objects.for_company(company)
        .filter(is_active=True, user_id__in=members)
        .select_related("user")
        .prefetch_related("allowances")
    )


@transaction.atomic
def create_run(company, *, year: int, month: int, user) -> PayrollRun:
    today = timezone.localdate()
    if (year, month) > (today.year, today.month):
        raise ValidationError({"month": _("You can't run payroll for a future month.")})
    if PayrollRun.objects.for_company(company).filter(year=year, month=month).exists():
        raise ValidationError({"month": _("Payroll for this month already exists.")})
    run = PayrollRun(company=company, year=year, month=month, created_by=user)
    _copy_rates(run)
    run.save()
    for profile in _active_profiles(company):
        slip = Payslip(company=company, run=run, user=profile.user)
        _fill_from_profile(slip, profile, run)
        compute(slip, run).save()
    return run


@transaction.atomic
def recalculate(run: PayrollRun) -> PayrollRun:
    """Refresh a draft from current pay details, attendance and trips. Office-entered
    adjustments are kept. People added to payroll since are included; people taken
    off payroll are removed."""
    run = PayrollRun.objects.select_for_update().get(pk=run.pk)
    _expect_draft(run)
    _copy_rates(run)
    run.save()
    profiles = {p.user_id: p for p in _active_profiles(run.company)}
    existing = {s.user_id: s for s in run.payslips.all()}
    for user_id, slip in existing.items():
        if user_id not in profiles:
            slip.delete()
    for user_id, profile in profiles.items():
        slip = existing.get(user_id) or Payslip(company=run.company, run=run, user=profile.user)
        _fill_from_profile(slip, profile, run)
        compute(slip, run).save()
    return run


@transaction.atomic
def set_adjustments(slip: Payslip, adjustments: list[dict]) -> Payslip:
    run = PayrollRun.objects.select_for_update().get(pk=slip.run_id)
    _expect_draft(run)
    slip.adjustments = adjustments
    compute(slip, run)
    if slip.net_cents < 0:
        raise ValidationError({"adjustments": _("Deductions are more than the earnings.")})
    slip.save()
    return slip


@transaction.atomic
def finalize(run: PayrollRun, *, user) -> PayrollRun:
    run = PayrollRun.objects.select_for_update().get(pk=run.pk)
    _expect_draft(run)
    if not run.payslips.exists():
        raise ValidationError({"status": _("There are no payslips in this payroll.")})
    run.status = PayrollRun.Status.FINALIZED
    run.finalized_at = timezone.now()
    run.finalized_by = user
    run.save()
    period = f"{run.year}-{run.month:02d}"
    for slip in run.payslips.select_related("user"):
        transaction.on_commit(
            lambda slip=slip: notify(
                run.company,
                [slip.user],
                kind="payslip_ready",
                render=lambda: (_("Your payslip for %(period)s is ready") % {"period": period}, ""),
                link=f"/payslips/{slip.pk}",
                data={"payslip_id": slip.pk},
                dedupe_key=f"payslip:{slip.pk}",
                email=False,
            )
        )
    return run


@transaction.atomic
def mark_paid(slip: Payslip, *, method: str, ref: str = "") -> Payslip:
    run = PayrollRun.objects.get(pk=slip.run_id)
    if run.status != PayrollRun.Status.FINALIZED:
        raise ValidationError({"status": _("Finalize the payroll before marking payments.")})
    slip.paid_at = timezone.now()
    slip.paid_method = method
    slip.paid_ref = ref
    slip.save(update_fields=["paid_at", "paid_method", "paid_ref", "updated_at"])
    return slip


def run_totals(run: PayrollRun) -> dict:
    keys = ["gross_cents", "deductions_cents", "net_cents", "epf_employee_cents", "epf_employer_cents", "etf_cents"]
    agg = run.payslips.aggregate(**{k: Sum(k) for k in keys}, count=Count("id"))
    out = {k: agg[k] or 0 for k in keys}
    out["count"] = agg["count"]
    out["epf_total_cents"] = out["epf_employee_cents"] + out["epf_employer_cents"]
    out["paid_count"] = run.payslips.filter(paid_at__isnull=False).count()
    return out
