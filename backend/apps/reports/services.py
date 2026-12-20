"""Business reports. All money in cents, periods are calendar months in Sri Lanka time.

- Earned: finished trips (completed in the month), at their final price
  (rental + driver + extra km + extra charges − discount).
- Cash: money actually received in the month (advance + balance), less refunds.
  Security deposits are held money, reported separately.
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, F, Q, Sum, Value
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone

from apps.accounts.models import Membership
from apps.bookings.models import Booking
from apps.feedback.models import Review
from apps.fleet.models import PartnerAgreement, Vehicle
from apps.payments.models import Payment
from apps.payroll.services import month_bounds, pct

S = Booking.Status
P = Payment.Kind
GRAND = F("total_cents") + F("extra_km_cents") + F("extra_charges_cents") - F("discount_cents")


def _sum(qs, expr) -> int:
    return qs.aggregate(v=Coalesce(Sum(expr), Value(0)))["v"]


def _completed(company, start, end):
    return Booking.objects.for_company(company).filter(status=S.COMPLETED, completed_at__gte=start, completed_at__lt=end)


def _cash(company, start, end) -> dict:
    qs = Payment.objects.for_company(company).filter(status=Payment.Status.SUCCEEDED, received_at__gte=start, received_at__lt=end)
    by = dict(qs.values_list("kind").annotate(s=Sum("amount_cents")))
    received = by.get(P.ADVANCE, 0) + by.get(P.BALANCE, 0)
    refunds = by.get(P.REFUND, 0)
    return {
        "received_cents": received,
        "refunds_cents": refunds,
        "net_cents": received - refunds,
        "deposits_in_cents": by.get(P.DEPOSIT, 0),
        "deposits_out_cents": by.get(P.DEPOSIT_REFUND, 0),
    }


def outstanding(company) -> dict:
    """Finished trips that still have money owed by the customer."""
    paid = Coalesce(
        Sum("payments__amount_cents", filter=Q(payments__status="succeeded", payments__kind__in=[P.ADVANCE, P.BALANCE])),
        Value(0),
    ) - Coalesce(Sum("payments__amount_cents", filter=Q(payments__status="succeeded", payments__kind=P.REFUND)), Value(0))
    rows = (
        Booking.objects.for_company(company)
        .filter(status=S.COMPLETED)
        .annotate(due=GRAND - paid)
        .filter(due__gt=0)
        .order_by("completed_at")
        .values("pk", "reference", "due", "completed_at", "customer__full_name", "customer__user__phone")
    )
    rows = list(rows)
    return {
        "count": len(rows),
        "total_cents": sum(r["due"] for r in rows),
        "items": [
            {
                "id": r["pk"],
                "reference": r["reference"],
                "due_cents": r["due"],
                "completed_at": r["completed_at"],
                "customer": r["customer__full_name"] or r["customer__user__phone"],
            }
            for r in rows[:20]
        ],
    }


def overview(company, year: int, month: int) -> dict:
    _first, _last, start, end = month_bounds(year, month)
    done = _completed(company, start, end)
    created = Booking.objects.for_company(company).filter(created_at__gte=start, created_at__lt=end).exclude(status=S.DRAFT)
    reviews = Review.objects.for_company(company).filter(created_at__gte=start, created_at__lt=end)

    return {
        "period": {"year": year, "month": month},
        "earned_cents": _sum(done, GRAND),
        "trips_completed": done.count(),
        "rental_days": _sum(done, "days"),
        "extra_km_cents": _sum(done, "extra_km_cents"),
        "bookings_made": created.count(),
        "bookings_cancelled": created.filter(status=S.CANCELLED).count(),
        "website_share": round(100 * created.filter(source="website").count() / created.count()) if created.count() else None,
        "cash": _cash(company, start, end),
        "outstanding": outstanding(company),
        "rating": {
            "average": round(reviews.aggregate(a=Avg("rating"))["a"], 2) if reviews.exists() else None,
            "count": reviews.count(),
        },
        "series": revenue_series(company, year, month),
    }


def revenue_series(company, year: int, month: int) -> list[dict]:
    """Earned and cash received for the 12 months ending with this one."""
    end = month_bounds(year, month)[3]
    series_start = month_bounds(*_add_months(year, month, -11))[2]
    earned_by = {
        r["m"].date(): r["v"]
        for r in Booking.objects.for_company(company)
        .filter(status=S.COMPLETED, completed_at__gte=series_start, completed_at__lt=end)
        .annotate(m=TruncMonth("completed_at"))
        .values("m")
        .annotate(v=Sum(GRAND))
    }
    cash_by = {
        r["m"].date(): r["v"]
        for r in Payment.objects.for_company(company)
        .filter(status="succeeded", kind__in=[P.ADVANCE, P.BALANCE], received_at__gte=series_start, received_at__lt=end)
        .annotate(m=TruncMonth("received_at"))
        .values("m")
        .annotate(v=Sum("amount_cents"))
    }
    series = []
    for i in range(-11, 1):
        y, m = _add_months(year, month, i)
        key = date(y, m, 1)
        series.append({"year": y, "month": m, "earned_cents": earned_by.get(key, 0), "cash_cents": cash_by.get(key, 0)})
    return series


# Hires that went ahead: confirmed, on the road or finished.
HIRED = [S.CONFIRMED, S.ONGOING, S.COMPLETED]


def dashboard(company, year: int, month: int) -> dict:
    """Hires starting in the month, per vehicle (count and booked value) and per
    driver (count and days), plus the 12-month revenue trend."""
    _first, _last, start, end = month_bounds(year, month)
    hires = Booking.objects.for_company(company).filter(status__in=HIRED, start_at__gte=start, start_at__lt=end)
    by_vehicle = (
        hires.values("vehicle_id", "vehicle__registration_no", "vehicle__make", "vehicle__model")
        .annotate(n=Count("id"), v=Sum(GRAND))
        .order_by("-v", "-n", "vehicle__registration_no")
    )
    by_driver = (
        hires.filter(driver__isnull=False)
        .values("driver_id", "driver__full_name", "driver__phone")
        .annotate(n=Count("id"), d=Sum("days"))
        .order_by("-n", "-d", "driver__full_name")
    )
    return {
        "period": {"year": year, "month": month},
        "hires": hires.count(),
        "income_cents": _sum(hires, GRAND),
        "vehicles": [
            {
                "vehicle_id": r["vehicle_id"],
                "registration_no": r["vehicle__registration_no"],
                "name": f'{r["vehicle__make"]} {r["vehicle__model"]}',
                "hires": r["n"],
                "income_cents": r["v"] or 0,
            }
            for r in by_vehicle
        ],
        "drivers": [
            {"user_id": r["driver_id"], "name": r["driver__full_name"] or r["driver__phone"], "hires": r["n"], "days": r["d"] or 0}
            for r in by_driver
        ],
        "series": revenue_series(company, year, month),
    }


def payroll_payouts(company, year: int, month: int) -> dict:
    """Salaries for the month. Uses the payroll run once it exists; before that,
    an estimate worked out the same way from pay profiles, trips and attendance
    so far (without office adjustments)."""
    from apps.payroll import services as payroll
    from apps.payroll.models import PayrollRun, Payslip

    run = PayrollRun.objects.for_company(company).filter(year=year, month=month).first()
    if run:
        slips = list(run.payslips.select_related("user"))
        source = run.status  # draft | finalized
    else:
        run_ = PayrollRun(company=company, year=year, month=month)
        payroll._copy_rates(run_)
        slips = []
        for profile in payroll._active_profiles(company):
            slip = Payslip(company=company, run=run_, user=profile.user)
            payroll._fill_from_profile(slip, profile, run_)
            slips.append(payroll.compute(slip, run_))
        source = "estimate"
    roles = dict(
        Membership.objects.filter(company=company, user_id__in=[s.user_id for s in slips], is_active=True).values_list("user_id", "role")
    )
    items = [
        {
            "user_id": s.user_id,
            "name": s.employee_name,
            "designation": s.designation,
            "role": roles.get(s.user_id, ""),
            "trips": s.trips_count,
            "gross_cents": s.gross_cents,
            "net_cents": s.net_cents,
            "employer_cents": s.epf_employer_cents + s.etf_cents,
            "paid_at": s.paid_at,
            "bank_name": s.bank_name,
            "account_no": s.account_no,
        }
        for s in sorted(slips, key=lambda s: (roles.get(s.user_id) != "driver", s.employee_name))
    ]
    net = sum(i["net_cents"] for i in items)
    return {
        "source": source,
        "run_id": run.pk if run else None,
        "items": items,
        "net_cents": net,
        "employer_cents": sum(i["employer_cents"] for i in items),
        "paid_cents": sum(i["net_cents"] for i in items if i["paid_at"]),
    }


def payouts(company, year: int, month: int) -> dict:
    """Everything the company pays out for the month: salaries and partner shares."""
    salaries = payroll_payouts(company, year, month)
    partners = partner_payouts(company, year, month)
    return {
        "period": {"year": year, "month": month},
        "salaries": salaries,
        "partners": partners,
        "total_cents": salaries["net_cents"] + salaries["employer_cents"] + partners["total_cents"],
    }


def _add_months(year: int, month: int, n: int) -> tuple[int, int]:
    idx = year * 12 + (month - 1) + n
    return idx // 12, idx % 12 + 1


def _overlap_days(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> Decimal:
    secs = (min(a_end, b_end) - max(a_start, b_start)).total_seconds()
    return Decimal(max(0, secs)) / Decimal(86400)


def _terms(a) -> str:
    if a.payout_type == PartnerAgreement.PayoutType.PERCENT:
        p = a.owner_percent
        return f"{int(p) if p == int(p) else p.normalize()}%"
    if a.payout_type == PartnerAgreement.PayoutType.FIXED_PER_HIRE:
        return "per_hire"
    return "fixed"


def _owner_shares(company, vehicle_id, agreements, first: date, last: date, month_days: int) -> list[dict]:
    """What each agreement earns for the part of the month it covered. A percentage
    applies only to trips completed while that agreement was active, so an owner
    change mid-month pays each owner for their own days."""
    tz = timezone.get_current_timezone()
    out = []
    for a in sorted(agreements, key=lambda a: a.start_date):
        s, e = max(a.start_date, first), min(a.end_date or last, last)
        if e < s:
            continue
        active_days = (e - s).days + 1
        start = datetime.combine(s, time.min, tz)
        end = datetime.combine(e + timedelta(days=1), time.min, tz)
        trips = _completed(company, start, end).filter(vehicle_id=vehicle_id)
        earned = _sum(trips, GRAND)
        if a.payout_type == PartnerAgreement.PayoutType.PERCENT:
            share = pct(earned, a.owner_percent)
        elif a.payout_type == PartnerAgreement.PayoutType.FIXED_PER_HIRE:
            share = trips.count() * a.hire_amount_cents
        else:
            share = round(a.monthly_amount_cents * active_days / month_days)
        out.append(
            {
                "owner": {"id": a.owner_id, "name": a.owner.name},
                "terms": _terms(a),
                "active_days": active_days,
                "trips": trips.count(),
                "earned_cents": earned,
                "share_cents": share,
            }
        )
    return out


def vehicles(company, year: int, month: int) -> dict:
    first, last, start, end = month_bounds(year, month)
    month_days = (last - first).days + 1
    rented = (
        Booking.objects.for_company(company)
        .filter(status__in=[S.CONFIRMED, S.ONGOING, S.COMPLETED], start_at__lt=end, end_at__gt=start)
        .values("vehicle_id", "start_at", "end_at")
    )
    busy: dict[int, Decimal] = {}
    for b in rented:
        busy[b["vehicle_id"]] = busy.get(b["vehicle_id"], Decimal(0)) + _overlap_days(b["start_at"], b["end_at"], start, end)
    earned = {
        r["vehicle_id"]: r
        for r in _completed(company, start, end).values("vehicle_id").annotate(v=Sum(GRAND), n=Count("id"), d=Sum("days"))
    }
    agreements: dict[int, list] = {}
    for a in PartnerAgreement.objects.for_company(company).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=first), start_date__lte=last
    ).select_related("owner"):
        agreements.setdefault(a.vehicle_id, []).append(a)

    rows = []
    for v in Vehicle.objects.for_company(company).order_by("registration_no"):
        e = earned.get(v.pk, {})
        revenue = e.get("v") or 0
        days_busy = min(Decimal(month_days), busy.get(v.pk, Decimal(0)))
        if not revenue and not days_busy and v.status != "active" and v.pk not in agreements:
            continue
        row = {
            "vehicle_id": v.pk,
            "registration_no": v.registration_no,
            "name": f"{v.make} {v.model}",
            "ownership": v.ownership,
            "trips": e.get("n") or 0,
            "earned_cents": revenue,
            "days_rented": float(round(days_busy, 1)),
            "utilisation": round(float(days_busy) * 100 / month_days),
            "owner": None,
            "owner_share_cents": 0,
        }
        shares = _owner_shares(company, v.pk, agreements.get(v.pk, []), first, last, month_days)
        if shares:
            main = max(shares, key=lambda x: x["active_days"])  # shown on the vehicle row
            row["owner"] = main["owner"]
            row["terms"] = main["terms"] if len(shares) == 1 else "mixed"
            row["owner_share_cents"] = sum(x["share_cents"] for x in shares)
        row["shares"] = shares
        row["company_share_cents"] = revenue - row["owner_share_cents"]
        rows.append(row)
    totals = {k: sum(r[k] for r in rows) for k in ("earned_cents", "owner_share_cents", "company_share_cents", "trips")}
    return {"period": {"year": year, "month": month}, "days_in_month": month_days, "rows": rows, "totals": totals}


def partner_payouts(company, year: int, month: int) -> dict:
    data = vehicles(company, year, month)
    owners: dict[int, dict] = {}
    for r in data["rows"]:
        for sh in r["shares"]:
            o = owners.setdefault(sh["owner"]["id"], {"owner_id": sh["owner"]["id"], "name": sh["owner"]["name"], "vehicles": [], "payable_cents": 0})
            o["vehicles"].append(
                {k: r[k] for k in ("vehicle_id", "registration_no", "name", "days_rented")}
                | {"trips": sh["trips"], "earned_cents": sh["earned_cents"], "owner_share_cents": sh["share_cents"], "terms": sh["terms"]}
            )
            o["payable_cents"] += sh["share_cents"]
    from apps.fleet.models import PartnerOwner

    bank = {
        p.pk: {"bank_name": p.bank_name, "bank_account_no": p.bank_account_no, "phone": p.phone}
        for p in PartnerOwner.objects.for_company(company).filter(pk__in=owners)
    }
    items = sorted(owners.values(), key=lambda o: o["name"])
    for o in items:
        o.update(bank.get(o["owner_id"], {}))
    return {"period": data["period"], "owners": items, "total_cents": sum(o["payable_cents"] for o in items)}


def partner_detail(company, owner, year: int, month: int) -> dict:
    """One partner: their vehicles and agreements, what each vehicle earned and the
    partner's share for the month, and the last 12 months of shares."""
    today = timezone.localdate()
    vehicles: dict[int, dict] = {}
    for a in PartnerAgreement.objects.for_company(company).filter(owner=owner).select_related("vehicle").order_by("start_date"):
        v = vehicles.setdefault(
            a.vehicle_id,
            {
                "vehicle_id": a.vehicle_id,
                "registration_no": a.vehicle.registration_no,
                "name": f"{a.vehicle.make} {a.vehicle.model}",
                "status": a.vehicle.status,
                "agreements": [],
                "current": False,
            },
        )
        current = a.start_date <= today and (a.end_date is None or a.end_date >= today)
        v["current"] = v["current"] or current
        v["agreements"].append(
            {
                "id": a.pk,
                "terms": _terms(a),
                "start_date": a.start_date,
                "end_date": a.end_date,
                "current": current,
            }
        )

    def mine(y, m):
        data = partner_payouts(company, y, m)
        return next((o for o in data["owners"] if o["owner_id"] == owner.pk), None)

    this = mine(year, month)
    history = []
    for i in range(-11, 1):
        y, m = _add_months(year, month, i)
        o = this if i == 0 else mine(y, m)
        rows = o["vehicles"] if o else []
        history.append(
            {
                "year": y,
                "month": m,
                "trips": sum(r["trips"] for r in rows),
                "earned_cents": sum(r["earned_cents"] for r in rows),
                "owner_share_cents": o["payable_cents"] if o else 0,
            }
        )
    return {
        "period": {"year": year, "month": month},
        "owner": {"id": owner.pk, "name": owner.name},
        "vehicles": sorted(vehicles.values(), key=lambda v: (not v["current"], v["registration_no"])),
        "month": {
            "rows": this["vehicles"] if this else [],
            "earned_cents": sum(r["earned_cents"] for r in this["vehicles"]) if this else 0,
            "payable_cents": this["payable_cents"] if this else 0,
        },
        "history": history,
        "year_earned_cents": sum(h["earned_cents"] for h in history),
        "year_share_cents": sum(h["owner_share_cents"] for h in history),
    }


def parse_month(value: str | None, today: date) -> tuple[int, int]:
    try:
        y, m = (int(x) for x in (value or "").split("-"))
        if 2000 <= y <= 2100 and 1 <= m <= 12:
            return y, m
    except ValueError:
        pass
    return today.year, today.month


