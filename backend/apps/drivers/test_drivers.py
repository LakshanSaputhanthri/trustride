from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Membership, User
from apps.bookings import services as bs_services
from apps.bookings.models import Booking, BookingSettings
from apps.bookings.test_bookings import at, customer_client, draft, iso, make_vehicle
from apps.drivers.models import DriverLeave, DriverProfile
from apps.drivers.services import send_licence_alerts
from apps.notifications.models import Notification
from apps.payments.models import Payment

pytestmark = pytest.mark.django_db
TODAY = lambda: timezone.localdate()  # noqa: E731


def client_for(user, company):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}", HTTP_X_TENANT=company.slug)
    return c


@pytest.fixture
def sms(monkeypatch):
    out = []
    monkeypatch.setattr("apps.notifications.tasks.send_sms", lambda p, m: out.append((p, m)))
    return out


@pytest.fixture
def commit(django_capture_on_commit_callbacks):
    return lambda: django_capture_on_commit_callbacks(execute=True)


@pytest.fixture
def setup(company):
    BookingSettings.for_company(company)
    return company


def register(owner, phone="0775550000", name="Saman Perera", **extra):
    body = {"phone": phone, "full_name": name, "licence_no": "B1234567",
            "licence_expires_on": str(TODAY() + timedelta(days=400)), **extra}
    return owner.post("/api/drivers/", body, format="json")


@pytest.fixture
def driver(owner, setup):
    res = register(owner)
    assert res.status_code == 201, res.data
    return User.objects.get(phone="+94775550000")


@pytest.fixture
def driver_api(driver, company):
    return client_for(driver, company)


def confirmed_trip(company, owner, driver, start=3, days=2):
    cust = customer_client(company, phone=f"+9477123{Booking.objects.count():04d}")
    v = make_vehicle(company, f"V-{Booking.objects.count()}")
    ref = draft(cust, v, start=start, days=days, with_driver=True).data["reference"]
    b = Booking.objects.get(reference=ref)
    owner.post(f"/api/bookings/{b.pk}/record_payment/", {"kind": "advance", "method": "cash", "amount_cents": b.advance_due_cents}, format="json")
    res = owner.post(f"/api/bookings/{b.pk}/approve/", {"driver": driver.pk}, format="json")
    assert res.status_code == 200, res.data
    return Booking.objects.get(pk=b.pk)


# --- Office: registering drivers ---------------------------------------------------


class TestRegister:
    def test_register_creates_login_and_profile(self, owner, company, setup):
        res = register(owner)
        assert res.status_code == 201, res.data
        assert res.data["phone"] == "+94775550000" and res.data["is_active"] is True
        assert res.data["licence_status"] == "ok"
        assert Membership.objects.get(company=company, user__phone="+94775550000").role == "driver"

    def test_existing_staff_member_cannot_become_driver(self, owner, staff, setup):
        res = register(owner, phone=staff.user.phone)
        assert res.status_code == 400 and "phone" in res.data

    def test_duplicate_driver_rejected(self, owner, driver):
        assert register(owner).status_code == 400

    def test_same_person_can_drive_for_two_companies(self, owner, driver, member_client, other_company):
        other_owner = member_client(other_company, "owner", phone="+94779990000")
        res = other_owner.post("/api/drivers/", {"phone": "0775550000", "full_name": "Saman"}, format="json", HTTP_X_TENANT="xyz")
        assert res.status_code == 201
        assert other_owner.get("/api/drivers/", HTTP_X_TENANT="xyz").data["count"] == 1

    def test_staff_can_view_but_not_register(self, staff, driver):
        assert staff.get("/api/drivers/").data["count"] == 1
        assert register(staff, phone="0775550001").status_code == 403

    def test_deactivate_and_filter(self, owner, driver):
        p = DriverProfile.objects.get()
        res = owner.patch(f"/api/drivers/{p.pk}/", {"is_active": False, "full_name": "Saman P."}, format="json")
        assert res.status_code == 200 and res.data["is_active"] is False and res.data["full_name"] == "Saman P."
        assert owner.get("/api/drivers/?active=true").data["count"] == 0
        assert owner.get("/api/drivers/?active=false").data["count"] == 1

    def test_phone_cannot_change(self, owner, driver):
        p = DriverProfile.objects.get()
        assert owner.patch(f"/api/drivers/{p.pk}/", {"phone": "0779999999"}, format="json").status_code == 400

    def test_licence_file_is_private(self, owner, staff, driver, api):
        p = DriverProfile.objects.get()
        f = SimpleUploadedFile("lic.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        res = owner.patch(f"/api/drivers/{p.pk}/", {"licence_file": f}, format="multipart")
        assert res.status_code == 200 and res.data["licence_url"].endswith(f"/api/drivers/{p.pk}/licence/")
        assert staff.get(f"/api/drivers/{p.pk}/licence/").status_code == 200
        assert api.get(f"/api/drivers/{p.pk}/licence/", HTTP_X_TENANT="abc").status_code == 401

    def test_other_company_cannot_see_driver(self, driver, member_client, other_company):
        outsider = member_client(other_company, "owner", phone="+94779990000")
        p = DriverProfile.objects.get()
        assert outsider.get(f"/api/drivers/{p.pk}/", HTTP_X_TENANT="xyz").status_code == 404


# --- Assignment rules ------------------------------------------------------------------


class TestAssignment:
    def test_driver_notified_in_app_and_by_sms(self, owner, company, driver, sms, commit):
        with commit():
            b = confirmed_trip(company, owner, driver)
        n = Notification.objects.get(recipient=driver, kind="trip_assigned")
        assert n.link == f"/trips/{b.reference}"
        assert any(p == driver.phone and b.reference in m for p, m in sms)

    def test_reassigning_tells_old_driver(self, owner, company, driver, sms, commit):
        b = confirmed_trip(company, owner, driver)
        register(owner, phone="0775550001", name="Nuwan")
        other = User.objects.get(phone="+94775550001")
        with commit():
            res = owner.post(f"/api/bookings/{b.pk}/assign_driver/", {"driver": other.pk}, format="json")
        assert res.status_code == 200
        assert Notification.objects.filter(recipient=driver, kind="trip_removed").exists()
        assert Notification.objects.filter(recipient=other, kind="trip_assigned").exists()

    def test_cancel_tells_driver(self, owner, company, driver, commit):
        b = confirmed_trip(company, owner, driver)
        with commit():
            owner.post(f"/api/bookings/{b.pk}/cancel/", {"reason": "x"}, format="json")
        assert Notification.objects.filter(recipient=driver, kind="trip_removed").exists()

    def test_driver_on_leave_cannot_be_assigned(self, owner, company, driver):
        start = timezone.localtime(at(3)).date()
        DriverLeave.objects.create(company=company, driver=driver, start_date=start, end_date=start)
        cust = customer_client(company)
        v = make_vehicle(company)
        ref = draft(cust, v, with_driver=True).data["reference"]
        b = Booking.objects.get(reference=ref)
        owner.post(f"/api/bookings/{b.pk}/record_payment/", {"kind": "advance", "method": "cash", "amount_cents": b.advance_due_cents}, format="json")
        res = owner.post(f"/api/bookings/{b.pk}/approve/", {"driver": driver.pk}, format="json")
        assert res.status_code == 400 and "leave" in str(res.data["driver"])
        listed = owner.get("/api/bookings/drivers/", {"from": iso(at(3)), "to": iso(at(5))}).data
        assert listed[0]["on_leave"] is True and listed[0]["available"] is False

    def test_expired_licence_blocks_assignment(self, owner, company, driver):
        DriverProfile.objects.update(licence_expires_on=timezone.localtime(at(3)).date())  # expires mid-trip
        cust = customer_client(company)
        v = make_vehicle(company)
        b = Booking.objects.get(reference=draft(cust, v, with_driver=True).data["reference"])
        owner.post(f"/api/bookings/{b.pk}/record_payment/", {"kind": "advance", "method": "cash", "amount_cents": b.advance_due_cents}, format="json")
        res = owner.post(f"/api/bookings/{b.pk}/approve/", {"driver": driver.pk}, format="json")
        assert res.status_code == 400 and "licence" in str(res.data["driver"])

    def test_leave_over_a_trip_is_refused(self, owner, company, driver):
        b = confirmed_trip(company, owner, driver)
        day = timezone.localtime(b.start_at).date()
        res = owner.post("/api/driver-leaves/", {"driver": driver.pk, "start_date": str(day), "end_date": str(day)}, format="json")
        assert res.status_code == 400 and b.reference in str(res.data)


# --- Driver portal --------------------------------------------------------------------


class TestPortal:
    def test_only_drivers_use_portal(self, owner, staff, driver_api):
        assert owner.get("/api/driver/trips/").status_code == 403
        assert staff.get("/api/driver/me/").status_code == 403
        assert driver_api.get("/api/driver/me/").status_code == 200

    def test_drivers_cannot_use_office_api(self, driver_api):
        assert driver_api.get("/api/bookings/").status_code == 403
        assert driver_api.get("/api/drivers/").status_code == 403

    def test_sees_only_own_trips(self, owner, company, driver, driver_api):
        mine = confirmed_trip(company, owner, driver)
        register(owner, phone="0775550001", name="Nuwan")
        other = User.objects.get(phone="+94775550001")
        theirs = confirmed_trip(company, owner, other, start=10)
        refs = [t["reference"] for t in driver_api.get("/api/driver/trips/").data["results"]]
        assert refs == [mine.reference]
        assert driver_api.get(f"/api/driver/trips/{theirs.reference}/").status_code == 404
        trip = driver_api.get(f"/api/driver/trips/{mine.reference}/").data
        assert trip["customer"]["phone"].startswith("+94")
        assert "total_cents" not in trip and "advance_due_cents" not in trip

    def test_start_window_and_full_trip(self, owner, company, driver, driver_api):
        b = confirmed_trip(company, owner, driver)
        url = f"/api/driver/trips/{b.reference}/"
        assert driver_api.get(url).data["can_start"] is False
        assert driver_api.post(url + "start/", {"odometer_km": 100}, format="json").status_code == 400  # too early
        Booking.objects.filter(pk=b.pk).update(start_at=timezone.now() + timedelta(hours=2), end_at=timezone.now() + timedelta(days=1))
        res = driver_api.post(url + "start/", {"odometer_km": 100}, format="json")
        assert res.status_code == 200 and res.data["status"] == "ongoing"
        res = driver_api.post(url + "complete/", {"odometer_km": 90}, format="json")
        assert res.status_code == 400  # lower than start
        res = driver_api.post(url + "complete/", {"odometer_km": 250}, format="json")
        assert res.status_code == 200 and res.data["status"] == "completed"
        assert res.data["customer"].keys() == {"name"}  # phone hidden after the trip

    def test_collect_cash_balance(self, owner, company, driver, driver_api):
        b = confirmed_trip(company, owner, driver)
        Booking.objects.filter(pk=b.pk).update(status=Booking.Status.ONGOING)
        balance = Booking.objects.get(pk=b.pk).balance_cents()
        url = f"/api/driver/trips/{b.reference}/collect/"
        assert driver_api.post(url, {"amount_cents": balance + 1}, format="json").status_code == 400
        res = driver_api.post(url, {"amount_cents": balance}, format="json")
        assert res.status_code == 200 and res.data["balance_cents"] == 0
        p = Payment.objects.filter(kind="balance").get()
        assert p.method == "cash" and p.recorded_by == driver

    def test_own_leave(self, driver_api, owner, company, driver):
        tomorrow = TODAY() + timedelta(days=1)
        res = driver_api.post("/api/driver/leaves/", {"start_date": str(tomorrow), "end_date": str(tomorrow + timedelta(days=1)), "reason": "Wedding"}, format="json")
        assert res.status_code == 201, res.data
        assert owner.get("/api/driver-leaves/?current=1").data["results"][0]["driver_name"] == "Saman Perera"
        assert driver_api.post("/api/driver/leaves/", {"start_date": str(TODAY() - timedelta(days=1)), "end_date": str(TODAY())}, format="json").status_code == 400
        assert driver_api.delete(f"/api/driver/leaves/{res.data['id']}/").status_code == 204

    def test_inactive_driver_locked_out(self, owner, driver, driver_api):
        Membership.objects.filter(user=driver).update(is_active=False)
        assert driver_api.get("/api/driver/me/").status_code == 403


def test_licence_alerts_go_to_admins_and_driver(owner, company, driver):
    DriverProfile.objects.update(licence_expires_on=TODAY() + timedelta(days=5))
    assert send_licence_alerts(company) == 2
    assert send_licence_alerts(company) == 0  # once per bucket
    assert Notification.objects.get(recipient=driver).link == "/profile"
    assert Notification.objects.get(recipient=owner.user).level == "warning"


def test_sinhala_driver_gets_sinhala_sms(owner, company, driver, sms, commit):
    User.objects.filter(pk=driver.pk).update(preferred_language="si")
    driver.refresh_from_db()
    with commit():
        confirmed_trip(company, owner, driver)
    text = next(m for p, m in sms if p == driver.phone)
    assert "නව ගමන" in text
    assert Notification.objects.get(recipient=driver, kind="trip_assigned").title.startswith("නව ගමන")
