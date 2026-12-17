from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.billing import services
from apps.billing.models import Invoice, Plan, PlatformSettings, Subscription
from apps.bookings.models import Booking
from apps.bookings.test_bookings import make_vehicle
from apps.feedback.test_feedback import finished_booking
from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db
DEC = (2026, 12)
JAN_2 = date(2027, 1, 2)


@pytest.fixture
def plan():
    return Plan.objects.create(name="Growth", monthly_fee_cents=500_000, included_vehicles=2, per_vehicle_cents=50_000, commission_percent=Decimal("2"))


def subscribe(company, plan, **kw):
    return Subscription.objects.create(company=company, plan=plan, starts_on=date(2026, 1, 1), **kw)


def lines(company):
    return services.plan_lines(Subscription.objects.get(company=company), *DEC)


def test_all_parts_of_a_plan(company, plan):
    subscribe(company, plan)
    for i in range(4):
        make_vehicle(company, f"WP AA-{i}")
    make_vehicle(company, "WP AA-9", status="inactive")  # not billed
    _c, ref = finished_booking(company)  # adds one more vehicle -> 5 billable
    b = Booking.objects.get(reference=ref)
    Booking.objects.filter(pk=b.pk).update(completed_at=b.completed_at.replace(year=2026, month=12, day=10))
    ls = lines(company)
    assert ls[0]["unit_cents"] == 500_000 and ls[0]["quantity"] == 1
    assert ls[1]["quantity"] == 3 and ls[1]["unit_cents"] == 50_000
    assert ls[2]["unit_cents"] == round(b.grand_total_cents * 0.02)


def test_trial_and_proration(company, plan):
    subscribe(company, plan, trial_ends_on=date(2026, 12, 31))
    assert lines(company) == []
    Subscription.objects.filter(company=company).update(trial_ends_on=date(2026, 12, 21))  # 10 days billable
    ls = lines(company)
    assert ls[0]["quantity"] == Decimal("0.32")  # 10/31


def test_overrides_and_modes(company, plan):
    sub = subscribe(company, plan, monthly_fee_cents=0, commission_percent=Decimal("0"))
    assert lines(company) == []  # 0 vehicles above included, no fee
    sub.mode = "free"
    sub.monthly_fee_cents = None
    sub.save()
    assert lines(company) == []


def test_monthly_run_issues_numbers_and_notifies(company, owner, plan, django_capture_on_commit_callbacks):
    subscribe(company, plan)
    ps = PlatformSettings.get()
    ps.tax_label, ps.tax_percent = "VAT", Decimal("18")
    ps.save()
    with django_capture_on_commit_callbacks(execute=True):
        assert services.run_monthly_billing(JAN_2) == 1
    assert services.run_monthly_billing(JAN_2) == 0  # idempotent
    inv = Invoice.objects.get()
    assert inv.status == "issued" and inv.number.endswith("-0001")
    assert inv.tax_cents == 90_000 and inv.total_cents == 590_000
    assert Notification.objects.filter(recipient=owner.user, kind="invoice_issued").exists()


def test_company_sees_own_issued_invoices_and_uploads_slip(company, other_company, owner, staff, member_client, plan):
    subscribe(company, plan)
    services.run_monthly_billing(JAN_2)
    draft = Invoice.objects.create(company=company)  # drafts stay hidden
    data = owner.get("/api/billing/invoices/").data
    assert [i["id"] for i in data] != [] and draft.pk not in [i["id"] for i in data]
    inv_id = data[0]["id"]
    assert staff.get("/api/billing/invoices/").status_code == 403
    outsider = member_client(other_company, "owner")
    assert outsider.get(f"/api/billing/invoices/{inv_id}/", HTTP_X_TENANT=other_company.slug).status_code == 404
    slip = SimpleUploadedFile("slip.pdf", b"%PDF-1.4 x", content_type="application/pdf")
    res = owner.post(f"/api/billing/invoices/{inv_id}/upload_slip/", {"slip": slip}, format="multipart")
    assert res.status_code == 200 and res.data["has_slip"]
    summary = owner.get("/api/billing/summary/").data
    assert summary["unpaid_count"] == 1 and summary["subscription"]["plan"] == "Growth"
    assert summary["suspended"] is False


def test_overdue_reminders_weekly(company, owner, plan):
    subscribe(company, plan)
    services.run_monthly_billing(JAN_2)
    inv = Invoice.objects.get()
    later = inv.due_date + timedelta(days=1)
    assert services.send_overdue_reminders(later) == 1
    assert services.send_overdue_reminders(later + timedelta(days=1)) == 0
    services.mark_paid(inv)
    assert services.send_overdue_reminders(later + timedelta(days=10)) == 0


def test_one_failing_company_does_not_stop_the_run_and_rerun_issues_draft(company, other_company, plan, monkeypatch):
    subscribe(company, plan)
    subscribe(other_company, plan)
    real_issue = services.issue

    def flaky(inv):
        if inv.company_id == company.pk:
            raise RuntimeError("boom")
        return real_issue(inv)

    monkeypatch.setattr(services, "issue", flaky)
    assert services.run_monthly_billing(JAN_2) == 2
    assert Invoice.objects.get(company=other_company).status == "issued"
    assert Invoice.objects.get(company=company).status == "draft"
    monkeypatch.setattr(services, "issue", real_issue)
    services.run_monthly_billing(JAN_2)
    assert Invoice.objects.get(company=company).status == "issued"


def test_suspended_company_billed_up_to_suspension_and_can_still_pay(company, owner, plan):
    from datetime import datetime

    from django.utils import timezone

    from apps.companies.models import Company

    subscribe(company, plan)
    company.status = Company.Status.SUSPENDED
    company.save()
    Company.objects.filter(pk=company.pk).update(suspended_at=datetime(2026, 12, 11, 9, tzinfo=timezone.get_current_timezone()))
    assert services.run_monthly_billing(JAN_2) == 1
    inv = Invoice.objects.get()
    assert inv.lines.first().quantity == Decimal("0.32")  # Dec 1-10 = 10/31
    assert owner.get("/api/billing/invoices/").status_code == 200
    summary = owner.get("/api/billing/summary/").data
    assert summary["unpaid_count"] == 1 and summary["suspended"] is True
    assert owner.get("/api/fleet/vehicles/").status_code == 403  # rest of the app stays closed
    me = owner.get("/api/auth/me/").data
    assert me["memberships"][0]["suspended"] is True
    # Suspended all of January: nothing billed for it.
    assert services.run_monthly_billing(date(2027, 2, 2)) == 0
    company.status = Company.Status.ACTIVE
    company.save()
    assert Company.objects.get(pk=company.pk).suspended_at is None


def test_vehicle_charge_uses_month_end_count(company, plan):
    subscribe(company, plan)
    for i in range(3):
        make_vehicle(company, f"WP AB-{i}")
    services.record_vehicle_counts(date(2026, 12, 31))  # 3 at the end of December
    for i in range(5):
        make_vehicle(company, f"WP AC-{i}")  # added on Jan 1, before the run
    ls = lines(company)
    assert ls[1]["quantity"] == 1  # 3 - 2 included
