from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.drivers.test_drivers import client_for, commit, confirmed_trip, register, setup  # noqa: F401 (fixtures)
from apps.notifications.models import Notification
from apps.payroll.models import Attendance, Payslip
from apps.payroll.services import compute

pytestmark = pytest.mark.django_db
TODAY = timezone.localdate
RS = 100  # cents per rupee


def this_month():
    t = TODAY()
    return {"year": t.year, "month": t.month}


def add_profile(owner, user, **extra):
    body = {"user": user.pk, "basic_salary_cents": 0, **extra}
    res = owner.post("/api/payroll/profiles/", body, format="json")
    assert res.status_code == 201, res.data
    return res.data


def mark(client, user, day, status):
    return client.post("/api/payroll/attendance/bulk/", {"date": str(day), "items": [{"user": user.pk, "status": status}]}, format="json")


def run_month(owner):
    res = owner.post("/api/payroll/runs/", this_month(), format="json")
    assert res.status_code == 201, res.data
    return res.data


def slip_of(owner, run, user):
    return next(s for s in owner.get(f"/api/payroll/runs/{run['id']}/payslips/").data if s["user"] == user.pk)


class TestMaths:
    def test_monthly_salary_with_epf_and_no_pay(self, owner, staff, company):
        add_profile(
            owner, staff.user, basic_salary_cents=60_000 * RS, epf_etf=True,
            allowances=[{"name": "Travel", "amount_cents": 5_000 * RS, "epf_applicable": False},
                        {"name": "Cost of living", "amount_cents": 3_000 * RS, "epf_applicable": True}],
        )
        first = TODAY().replace(day=1)
        assert mark(staff, staff.user, first, "absent").status_code == 200  # office staff can mark
        run = run_month(owner)
        s = slip_of(owner, run, staff.user)
        assert s["no_pay_days"] == "1.0" and s["no_pay_cents"] == 2_000 * RS  # 60,000 / 30
        assert s["gross_cents"] == (58_000 + 5_000 + 3_000) * RS
        assert s["epf_base_cents"] == (58_000 + 3_000) * RS
        assert s["epf_employee_cents"] == 4_880 * RS  # 8% of 61,000
        assert s["epf_employer_cents"] == 7_320 * RS  # 12%
        assert s["etf_cents"] == 1_830 * RS  # 3%
        assert s["net_cents"] == (66_000 - 4_880) * RS
        assert run["totals"]["epf_total_cents"] == 12_200 * RS

    def test_half_day_and_paid_leave(self, owner, staff):
        add_profile(owner, staff.user, basic_salary_cents=30_000 * RS)
        first = TODAY().replace(day=1)
        mark(owner, staff.user, first, "half_day")
        s = slip_of(owner, run_month(owner), staff.user)
        assert s["no_pay_cents"] == 500 * RS and s["epf_employee_cents"] == 0

    def test_per_trip_and_per_day_driver(self, owner, company, setup):  # noqa: F811
        register(owner)
        driver = User.objects.get(phone="+94775550000")
        add_profile(owner, driver, trip_rate_cents=1_500 * RS, day_rate_cents=2_000 * RS, epf_etf=True)
        b1 = confirmed_trip(company, owner, driver, start=3, days=2)
        b2 = confirmed_trip(company, owner, driver, start=10, days=1)
        confirmed_trip(company, owner, driver, start=20, days=1)  # not completed: not paid
        Booking.objects.filter(pk__in=[b1.pk, b2.pk]).update(status=Booking.Status.COMPLETED, completed_at=timezone.now())
        s = slip_of(owner, run_month(owner), driver)
        assert s["trips_count"] == 2 and s["trip_days"] == 3
        assert s["gross_cents"] == (2 * 1_500 + 3 * 2_000) * RS
        assert s["epf_employee_cents"] == 720 * RS  # 8% of 9,000

    def test_adjustments(self, owner, staff):
        add_profile(owner, staff.user, basic_salary_cents=40_000 * RS)
        s = slip_of(owner, run_month(owner), staff.user)
        res = owner.post(f"/api/payroll/payslips/{s['id']}/adjustments/", {"adjustments": [
            {"name": "Overtime", "amount_cents": 4_000 * RS, "kind": "earning"},
            {"name": "Salary advance", "amount_cents": 10_000 * RS, "kind": "deduction"},
        ]}, format="json")
        assert res.status_code == 200, res.data
        assert res.data["gross_cents"] == 44_000 * RS and res.data["net_cents"] == 34_000 * RS
        res = owner.post(f"/api/payroll/payslips/{s['id']}/adjustments/", {"adjustments": [
            {"name": "Loan", "amount_cents": 50_000 * RS, "kind": "deduction"}]}, format="json")
        assert res.status_code == 400

    def test_rounding_is_half_up(self):
        from apps.payroll.models import PayrollRun

        run = PayrollRun(epf_employee_rate=8, epf_employer_rate=12, etf_rate=3)
        slip = compute(Payslip(basic_cents=12_345, epf_etf=True, allowances=[], adjustments=[]), run)
        assert slip.epf_employee_cents == 988  # 987.6


class TestRunLifecycle:
    def test_recalculate_keeps_adjustments_and_adds_new_people(self, owner, staff, member_client, company):
        profile = add_profile(owner, staff.user, basic_salary_cents=40_000 * RS)
        run = run_month(owner)
        s = slip_of(owner, run, staff.user)
        owner.post(f"/api/payroll/payslips/{s['id']}/adjustments/", {"adjustments": [{"name": "Bonus", "amount_cents": 100 * RS, "kind": "earning"}]}, format="json")
        other = member_client(company, "staff")
        add_profile(owner, other.user, basic_salary_cents=10_000 * RS)
        owner.patch(f"/api/payroll/profiles/{profile['id']}/", {"basic_salary_cents": 45_000 * RS}, format="json")
        assert owner.post(f"/api/payroll/runs/{run['id']}/recalculate/").status_code == 200
        slips = owner.get(f"/api/payroll/runs/{run['id']}/payslips/").data
        assert len(slips) == 2
        mine = next(x for x in slips if x["user"] == staff.user.pk)
        assert mine["basic_cents"] == 45_000 * RS and mine["gross_cents"] == 45_100 * RS

    def test_finalize_locks_notifies_and_shows_to_employee(self, owner, staff, commit):  # noqa: F811
        add_profile(owner, staff.user, basic_salary_cents=40_000 * RS, account_no="1234567890")
        run = run_month(owner)
        assert staff.get("/api/my/payslips/").data == []  # draft is hidden
        with commit():
            assert owner.post(f"/api/payroll/runs/{run['id']}/finalize/").status_code == 200
        assert Notification.objects.filter(recipient=staff.user, kind="payslip_ready").exists()
        mine = staff.get("/api/my/payslips/").data
        assert len(mine) == 1 and mine[0]["net_cents"] == 40_000 * RS
        assert mine[0]["account_no"] == "••••7890"
        assert owner.post(f"/api/payroll/runs/{run['id']}/recalculate/").status_code == 400
        assert owner.delete(f"/api/payroll/runs/{run['id']}/").status_code == 400
        assert mark(owner, staff.user, TODAY().replace(day=1), "absent").status_code == 400
        res = owner.post(f"/api/payroll/payslips/{mine[0]['id']}/pay/", {"method": "bank_transfer", "ref": "TX1"}, format="json")
        assert res.status_code == 200 and res.data["paid_at"]

    def test_one_run_per_month_and_no_future(self, owner):
        run_month(owner)
        assert owner.post("/api/payroll/runs/", this_month(), format="json").status_code == 400
        nxt = TODAY().replace(day=28) + timedelta(days=5)
        assert owner.post("/api/payroll/runs/", {"year": nxt.year, "month": nxt.month}, format="json").status_code == 400

    def test_inactive_profile_left_out(self, owner, staff):
        add_profile(owner, staff.user, basic_salary_cents=1_000 * RS, is_active=False)
        assert run_month(owner)["totals"]["count"] == 0

    def test_csv_export(self, owner, staff):
        User.objects.filter(pk=staff.user.pk).update(full_name="නිමල් පෙරේරා")
        add_profile(owner, staff.user, basic_salary_cents=40_000 * RS)
        run = run_month(owner)
        res = owner.get(f"/api/payroll/runs/{run['id']}/export/")
        text = res.content.decode("utf-8-sig")
        assert "නිමල් පෙරේරා" in text and "40000.00" in text


class TestAccess:
    def test_salaries_hidden_from_staff_and_drivers(self, owner, staff, company, setup):  # noqa: F811
        add_profile(owner, staff.user, basic_salary_cents=1)
        run = run_month(owner)
        assert staff.get("/api/payroll/profiles/").status_code == 403
        assert staff.get("/api/payroll/runs/").status_code == 403
        assert staff.get(f"/api/payroll/runs/{run['id']}/export/").status_code == 403
        assert staff.get("/api/payroll/settings/").status_code == 403
        register(owner)
        driver_api = client_for(User.objects.get(phone="+94775550000"), company)
        assert driver_api.get("/api/payroll/attendance/sheet/").status_code == 403
        assert driver_api.get("/api/my/payslips/").status_code == 200

    def test_only_members_get_pay_details(self, owner, other_company, member_client):
        outsider = member_client(other_company, "staff")
        res = owner.post("/api/payroll/profiles/", {"user": outsider.user.pk}, format="json")
        assert res.status_code == 400

    def test_other_company_cannot_read_payslip(self, owner, staff, other_company, member_client):
        add_profile(owner, staff.user, basic_salary_cents=1)
        s = slip_of(owner, run_month(owner), staff.user)
        outsider = member_client(other_company, "owner")
        assert outsider.get(f"/api/payroll/payslips/{s['id']}/").status_code == 404

    def test_attendance_sheet_and_rules(self, owner, staff, member_client, company):
        add_profile(owner, staff.user, basic_salary_cents=1)
        stranger = member_client(company, "staff")
        assert mark(owner, stranger.user, TODAY(), "present").status_code == 400  # no pay details
        assert mark(owner, staff.user, TODAY() + timedelta(days=1), "present").status_code == 400  # future
        assert mark(owner, staff.user, TODAY(), "present").status_code == 200
        assert mark(owner, staff.user, TODAY(), "half_day").status_code == 200  # updates, no duplicate
        assert Attendance.objects.count() == 1
        rows = owner.get(f"/api/payroll/attendance/sheet/?date={TODAY()}").data["rows"]
        assert rows[0]["record"]["status"] == "half_day"

    def test_settings(self, owner):
        res = owner.patch("/api/payroll/settings/", {"no_pay_divisor": 26, "employer_epf_no": "A/12345"}, format="json")
        assert res.status_code == 200 and res.data["no_pay_divisor"] == 26
        assert owner.patch("/api/payroll/settings/", {"etf_rate": "150"}, format="json").status_code == 400
