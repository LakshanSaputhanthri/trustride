from datetime import date

import pytest
from django.utils import timezone

from apps.bookings.models import Booking
from apps.feedback.test_feedback import finished_booking
from apps.fleet.models import PartnerAgreement, PartnerOwner, Vehicle

pytestmark = pytest.mark.django_db


def month():
    t = timezone.localdate()
    return f"{t.year}-{t.month:02d}"


def pay(owner, ref, kind, cents):
    b = Booking.objects.get(reference=ref)
    res = owner.post(f"/api/bookings/{b.pk}/record_payment/", {"kind": kind, "method": "cash", "amount_cents": cents}, format="json")
    assert res.status_code in (200, 201), res.data


def test_overview_money(company, owner):
    _c, ref = finished_booking(company)
    b = Booking.objects.get(reference=ref)
    Booking.objects.filter(pk=b.pk).update(extra_charges_cents=100_000)
    grand = b.total_cents + 100_000
    pay(owner, ref, "advance", 500_000)
    o = owner.get(f"/api/reports/overview/?month={month()}").data
    assert o["earned_cents"] == grand and o["trips_completed"] == 1 and o["rental_days"] == 2
    assert o["cash"]["received_cents"] == 500_000
    assert o["outstanding"]["count"] == 1 and o["outstanding"]["total_cents"] == grand - 500_000
    assert o["series"][-1]["earned_cents"] == grand and len(o["series"]) == 12
    pay(owner, ref, "balance", grand - 500_000)
    assert owner.get(f"/api/reports/overview/?month={month()}").data["outstanding"]["count"] == 0


def test_partner_shares(company, owner):
    _c, ref = finished_booking(company)
    b = Booking.objects.get(reference=ref)
    v = b.vehicle
    Vehicle.objects.filter(pk=v.pk).update(ownership="partner")
    p = PartnerOwner.objects.create(company=company, name="Sunil", phone="0715556666", bank_account_no="001")
    PartnerAgreement.objects.create(company=company, vehicle=v, owner=p, payout_type="percent", owner_percent=70, start_date=date(2020, 1, 1))
    rows = owner.get(f"/api/reports/vehicles/?month={month()}").data["rows"]
    row = next(r for r in rows if r["vehicle_id"] == v.pk)
    assert row["owner_share_cents"] == round(b.grand_total_cents * 0.7)
    assert row["terms"] == "70%"
    assert row["company_share_cents"] == b.grand_total_cents - row["owner_share_cents"]
    data = owner.get(f"/api/reports/partners/?month={month()}").data
    assert data["owners"][0]["payable_cents"] == row["owner_share_cents"]
    csv = owner.get(f"/api/reports/partners/?month={month()}&download=csv").content.decode("utf-8-sig")
    assert "Sunil" in csv and "TOTAL" in csv


def test_fixed_partner_amount_is_prorated(company, owner):
    from apps.bookings.test_bookings import make_vehicle

    v = make_vehicle(company, ownership="partner")
    p = PartnerOwner.objects.create(company=company, name="Kumari", phone="0715556667")
    today = timezone.localdate()
    first = today.replace(day=1)
    import calendar

    days = calendar.monthrange(today.year, today.month)[1]
    start = first.replace(day=days - 9)  # last 10 days of the month
    PartnerAgreement.objects.create(company=company, vehicle=v, owner=p, payout_type="fixed_monthly", monthly_amount_cents=3_100_000, start_date=start)
    row = next(r for r in owner.get(f"/api/reports/vehicles/?month={month()}").data["rows"] if r["vehicle_id"] == v.pk)
    assert row["owner_share_cents"] == round(3_100_000 * 10 / days)


def test_reports_for_owners_only(staff):
    assert staff.get("/api/reports/overview/").status_code == 403
    assert staff.get("/api/reports/partners/").status_code == 403


def test_owner_change_mid_month_pays_each_owner_for_their_own_trips(company, owner):
    _c, ref = finished_booking(company)
    b = Booking.objects.get(reference=ref)
    v = b.vehicle
    today = timezone.localdate()
    first = today.replace(day=1)
    import calendar

    last = first.replace(day=calendar.monthrange(today.year, today.month)[1])
    tz = timezone.get_current_timezone()
    from datetime import datetime, time, timedelta

    # One trip early in the month, one late.
    Booking.objects.filter(pk=b.pk).update(completed_at=datetime.combine(first + timedelta(days=2), time(12), tz))
    _c2, ref2 = finished_booking(company, phone="+94771230001")
    b2 = Booking.objects.get(reference=ref2)
    Booking.objects.filter(pk=b2.pk).update(vehicle=v, completed_at=datetime.combine(last - timedelta(days=1), time(12), tz))
    x = PartnerOwner.objects.create(company=company, name="X", phone="0715556668")
    y = PartnerOwner.objects.create(company=company, name="Y", phone="0715556669")
    mid = first + timedelta(days=9)
    PartnerAgreement.objects.create(company=company, vehicle=v, owner=x, payout_type="percent", owner_percent=50, start_date=date(2020, 1, 1), end_date=mid)
    PartnerAgreement.objects.create(company=company, vehicle=v, owner=y, payout_type="percent", owner_percent=40, start_date=mid + timedelta(days=1))
    data = owner.get(f"/api/reports/partners/?month={month()}").data
    pay = {o["name"]: o["payable_cents"] for o in data["owners"]}
    assert pay == {"X": round(b.grand_total_cents * 0.5), "Y": round(b2.grand_total_cents * 0.4)}
    row = next(r for r in owner.get(f"/api/reports/vehicles/?month={month()}").data["rows"] if r["vehicle_id"] == v.pk)
    assert row["owner_share_cents"] == pay["X"] + pay["Y"] and row["terms"] == "mixed"
