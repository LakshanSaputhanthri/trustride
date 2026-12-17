import logging
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Max, Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.companies.models import Company, Suspension
from apps.fleet.models import Vehicle
from apps.notifications.models import Notification
from apps.notifications.services import company_admins, notify
from apps.payroll.services import month_bounds, pct
from apps.reports.services import GRAND, _completed, _sum

from .models import Invoice, InvoiceLine, PlatformSettings, Subscription, VehicleCount

log = logging.getLogger(__name__)


def billable_vehicles(company) -> int:
    return Vehicle.objects.for_company(company).exclude(status=Vehicle.Status.INACTIVE).count()


def record_vehicle_counts(today=None) -> int:
    """Store each company's billable vehicles for the current month. Runs daily, late,
    so the month's last write is its month-end figure."""
    today = today or timezone.localdate()
    n = 0
    for company in Company.objects.filter(subscription__isnull=False):
        VehicleCount.objects.update_or_create(
            company=company, year=today.year, month=today.month,
            defaults={"count": billable_vehicles(company), "recorded_on": today},
        )
        n += 1
    return n


def vehicles_for_month(company, year: int, month: int) -> int:
    """Billable vehicles at the end of that month. Falls back to today's count when
    nothing was recorded (the current month, or before recording started)."""
    row = VehicleCount.objects.filter(company=company, year=year, month=month).first()
    return row.count if row else billable_vehicles(company)


def billable_periods(company, start: date, last: date) -> list[tuple[date, date]]:
    """The days from start to last that the company was not suspended, as (from, to) ranges.
    The day a suspension starts is not billed; the day it ends (restored) is."""
    periods = [(start, last)] if start <= last else []
    tz = timezone.get_current_timezone()
    for sus in Suspension.objects.filter(company=company, started_at__lt=datetime.combine(last + timedelta(days=1), time.min, tz)):
        off_from = timezone.localdate(sus.started_at)
        off_to = timezone.localdate(sus.ended_at) - timedelta(days=1) if sus.ended_at else last
        if off_to < start or off_from > last or off_to < off_from:
            continue
        kept = []
        for a, b in periods:
            if off_to < a or off_from > b:
                kept.append((a, b))
                continue
            if a < off_from:
                kept.append((a, off_from - timedelta(days=1)))
            if off_to < b:
                kept.append((off_to + timedelta(days=1), b))
        periods = kept
    return periods


def _rs(cents: int) -> str:
    return f"Rs {cents / 100:,.2f}"


def plan_lines(sub: Subscription, year: int, month: int) -> list[dict]:
    """The charges for one month, as invoice lines. Empty when nothing is due."""
    if sub.mode != Subscription.Mode.PLAN:
        return []
    first, last, start, end = month_bounds(year, month)
    month_days = (last - first).days + 1
    billable_from = max(sub.starts_on, (sub.trial_ends_on + timedelta(days=1)) if sub.trial_ends_on else sub.starts_on)
    periods = billable_periods(sub.company, max(billable_from, first), last)
    days = sum((b - a).days + 1 for a, b in periods)
    if not days:
        return []
    share = Decimal(days) / Decimal(month_days)
    label = f"{year}-{month:02d}"
    t = sub.terms()
    lines = []
    if t["monthly_fee_cents"]:
        desc = _("Subscription %(plan)s, %(period)s") % {"plan": sub.plan.name if sub.plan else "", "period": label}
        if days < month_days:
            desc += " " + _("(%(days)s of %(total)s days)") % {"days": days, "total": month_days}
        lines.append({"description": desc.replace("  ", " "), "quantity": share.quantize(Decimal("0.01")), "unit_cents": t["monthly_fee_cents"]})
    extra = vehicles_for_month(sub.company, year, month) - t["included_vehicles"]
    if t["per_vehicle_cents"] and extra > 0:
        lines.append(
            {
                "description": _("Vehicles above %(n)s included") % {"n": t["included_vehicles"]},
                "quantity": (Decimal(extra) * share).quantize(Decimal("0.01")),
                "unit_cents": t["per_vehicle_cents"],
            }
        )
    if t["commission_percent"]:
        # Only trips finished on billable (not suspended) days.
        tz = timezone.get_current_timezone()
        window = Q()
        for a, b in periods:
            window |= Q(completed_at__gte=datetime.combine(a, time.min, tz), completed_at__lt=datetime.combine(b + timedelta(days=1), time.min, tz))
        trips = _completed(sub.company, start, end).filter(window)
        value = _sum(trips, GRAND)
        if value:
            lines.append(
                {
                    "description": _("Commission %(pct)s%% on finished trips (%(n)s trips, %(value)s)")
                    % {"pct": t["commission_percent"].normalize(), "n": trips.count(), "value": _rs(value)},
                    "quantity": Decimal("1"),
                    "unit_cents": pct(value, t["commission_percent"]),
                }
            )
    return lines


def _totals(invoice: Invoice):
    ps = PlatformSettings.get()
    invoice.subtotal_cents = sum(line.amount_cents for line in invoice.lines.all())
    invoice.tax_label = ps.tax_label
    invoice.tax_percent = ps.tax_percent if ps.tax_label else Decimal("0")
    invoice.tax_cents = pct(invoice.subtotal_cents, invoice.tax_percent)
    invoice.total_cents = invoice.subtotal_cents + invoice.tax_cents


def recalc_totals(invoice: Invoice) -> Invoice:
    _totals(invoice)
    invoice.save(update_fields=["subtotal_cents", "tax_label", "tax_percent", "tax_cents", "total_cents", "updated_at"])
    return invoice


@transaction.atomic
def create_monthly_invoice(company: Company, year: int, month: int) -> Invoice | None:
    """A draft invoice for the month, or None if nothing is due or it was already made."""
    sub = Subscription.objects.filter(company=company).select_related("plan").first()
    if not sub:
        return None
    lines = plan_lines(sub, year, month)
    if not lines:
        return None
    try:
        with transaction.atomic():
            invoice = Invoice.objects.create(company=company, year=year, month=month)
    except IntegrityError:
        return None  # already billed
    for i, line in enumerate(lines):
        InvoiceLine.objects.create(invoice=invoice, sort_order=i, **line)
    return recalc_totals(invoice)


def _next_number(prefix: str, year: int) -> str:
    stem = f"{prefix}-{year}-"
    last = Invoice.objects.filter(number__startswith=stem).aggregate(m=Max("number"))["m"]
    n = int(last.rsplit("-", 1)[1]) + 1 if last else 1
    return f"{stem}{n:04d}"


@transaction.atomic
def issue(invoice: Invoice) -> Invoice:
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if invoice.status != Invoice.Status.DRAFT:
        return invoice
    ps = PlatformSettings.get()
    # Serialise numbering across the platform.
    PlatformSettings.objects.select_for_update().filter(pk=ps.pk).first()
    recalc_totals(invoice)
    today = timezone.localdate()
    invoice.number = _next_number(ps.invoice_prefix, today.year)
    invoice.status = Invoice.Status.ISSUED
    invoice.issue_date = today
    invoice.due_date = today + timedelta(days=ps.due_days)
    invoice.save()
    number, total, due = invoice.number, invoice.total_cents, invoice.due_date
    transaction.on_commit(
        lambda: notify(
            invoice.company,
            company_admins(invoice.company),
            kind="invoice_issued",
            render=lambda: (
                _("TrustRide invoice %(no)s: %(total)s") % {"no": number, "total": _rs(total)},
                _("Please pay by %(due)s.") % {"due": due},
            ),
            link=f"/billing/{invoice.pk}",
            data={"invoice_id": invoice.pk},
            dedupe_key=f"invoice:{invoice.pk}:issued",
        )
    )
    return invoice


def mark_paid(invoice: Invoice, ref: str = "") -> Invoice:
    invoice.status = Invoice.Status.PAID
    invoice.paid_at = timezone.now()
    invoice.payment_ref = ref or invoice.payment_ref
    invoice.save(update_fields=["status", "paid_at", "payment_ref", "updated_at"])
    return invoice


def run_monthly_billing(today=None) -> int:
    """Bill every subscribed company for last month, suspended ones included (they are
    charged up to the suspension). Safe to run again: a failure for one company does not
    stop the others, and a re-run issues drafts a failed run left behind."""
    today = today or timezone.localdate()
    year, month = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    auto = PlatformSettings.get().auto_issue
    made = 0
    for company in Company.objects.filter(subscription__isnull=False):
        try:
            invoice = create_monthly_invoice(company, year, month)
            if invoice:
                made += 1
            elif auto:
                invoice = Invoice.objects.filter(company=company, year=year, month=month, status=Invoice.Status.DRAFT).first()
            if invoice and auto:
                issue(invoice)
        except Exception:
            log.exception("Monthly billing failed for company %s (%s-%02d)", company.pk, year, month)
    return made


def send_overdue_reminders(today=None) -> int:
    today = today or timezone.localdate()
    sent = 0
    for invoice in Invoice.objects.filter(status=Invoice.Status.ISSUED, due_date__lt=today).select_related("company"):
        if invoice.reminded_on and (today - invoice.reminded_on).days < 7:
            continue
        number, total = invoice.number, invoice.total_cents
        notify(
            invoice.company,
            company_admins(invoice.company),
            kind="invoice_overdue",
            level=Notification.Level.WARNING,
            render=lambda number=number, total=total: (
                _("TrustRide invoice %(no)s is overdue") % {"no": number},
                _("Amount due: %(total)s.") % {"total": _rs(total)},
            ),
            link=f"/billing/{invoice.pk}",
            data={"invoice_id": invoice.pk},
            dedupe_key=f"invoice:{invoice.pk}:overdue:{today}",
        )
        invoice.reminded_on = today
        invoice.save(update_fields=["reminded_on", "updated_at"])
        sent += 1
    return sent
