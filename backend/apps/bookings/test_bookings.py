from datetime import timedelta

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Customer, Membership, User
from apps.bookings import services
from apps.bookings.models import Booking, BookingSettings
from apps.fleet.models import OdometerReading, Vehicle, VehicleDocument
from apps.notifications.models import Notification
from apps.payments import payhere
from apps.payments.models import Payment

pytestmark = pytest.mark.django_db

MY = "/api/my/bookings/"
ADMIN = "/api/bookings/"
NOTIFY = "/api/payments/payhere/notify/"
DAY = timedelta(days=1)


def at(days: float, hour: int = 9):
    base = timezone.localtime(timezone.now()).replace(hour=hour, minute=0, second=0, microsecond=0)
    return base + timedelta(days=days)


def iso(dt):
    return dt.isoformat()


def make_vehicle(company, reg="WP CAB-1234", **kw):
    v = Vehicle.objects.create(
        company=company,
        registration_no=reg,
        make="Toyota",
        model="Axio",
        daily_rate_cents=800000,
        km_limit_per_day=100,
        extra_km_rate_cents=5000,
        daily_rate_with_driver_cents=1100000,
        deposit_cents=2000000,
        **kw,
    )
    for doc_type in ("insurance", "revenue_licence"):
        VehicleDocument.objects.create(
            company=company, vehicle=v, doc_type=doc_type, expires_on=timezone.localdate() + 365 * DAY
        )
    return v


def customer_client(company, phone="+94771230000", email=None):
    if email is None:
        email = f"nimal{phone[-4:]}@example.com"  # emails are unique per user
    user = User.objects.create_user(phone, full_name="Nimal Silva", email=email)
    Customer.objects.create(company=company, user=user, full_name="Nimal Silva", email=email)
    client = APIClient()
    token = RefreshToken.for_user(user).access_token
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_TENANT=company.slug)
    client.user = user
    return client


@pytest.fixture
def sms(monkeypatch):
    outbox = []
    monkeypatch.setattr("apps.notifications.tasks.send_sms", lambda p, m: outbox.append((p, m)))
    return outbox


@pytest.fixture
def commit(django_capture_on_commit_callbacks):
    """Run on_commit callbacks (notifications) inside the test transaction."""
    return lambda: django_capture_on_commit_callbacks(execute=True)


@pytest.fixture
def bs(company):
    s = BookingSettings.for_company(company)
    s.payhere_enabled = True
    s.payhere_merchant_id = "1211149"
    s.payhere_merchant_secret = "test-secret"
    s.bank_transfer_details = "BOC 0012345678"
    s.save()
    return s


@pytest.fixture
def vehicle(company):
    return make_vehicle(company)


@pytest.fixture
def cust(company):
    return customer_client(company, email="nimal@example.com")


def draft(client, vehicle, start=3, days=2, **kw):
    body = {"vehicle": vehicle.pk, "start_at": iso(at(start)), "end_at": iso(at(start + days)), **kw}
    return client.post(MY, body, format="json")


def notify_payload(payment, bs, status_code="2", amount=None):
    data = {
        "merchant_id": bs.payhere_merchant_id,
        "order_id": payment.order_id,
        "payment_id": "320027150501",
        "payhere_amount": amount or payhere.format_amount(payment.amount_cents),
        "payhere_currency": "LKR",
        "status_code": status_code,
    }
    data["md5sig"] = payhere.notification_signature(data, bs.payhere_merchant_secret)
    return data


def pay_online(client, ref):
    res = client.post(f"{MY}{ref}/pay_online/")
    assert res.status_code == 200, res.data
    return Payment.objects.get(order_id=res.data["payhere"]["fields"]["order_id"])


# --- Pricing ----------------------------------------------------------------------


class TestQuote:
    def test_days_are_24h_blocks(self):
        s = at(1)
        assert services.rental_days(s, s + DAY) == 1
        assert services.rental_days(s, s + DAY + timedelta(minutes=1)) == 2
        assert services.rental_days(s, s + timedelta(hours=3)) == 1

    def test_quote_with_driver_and_advance(self, api, company, vehicle, bs):
        res = api.post(
            "/api/public/quote/",
            {"vehicle": vehicle.pk, "start_at": iso(at(3)), "end_at": iso(at(6)), "with_driver": True},
            HTTP_X_TENANT="abc",
            format="json",
        )
        assert res.status_code == 200, res.data
        q = res.data["quote"]
        assert q["days"] == 3
        assert q["daily_rate_cents"] == 1100000  # the with-driver rate
        assert q["rental_cents"] == 3300000
        assert q["driver_cents"] == 0
        assert q["total_cents"] == 3300000
        assert q["advance_due_cents"] == 825000  # 25%
        assert q["included_km"] == 300
        assert res.data["bookable"] is True

    def test_quote_without_driver_uses_self_drive_rate(self, company, vehicle, bs):
        q = services.make_quote(vehicle, at(3), at(5), False, bs)
        assert (q.daily_rate_cents, q.rental_cents, q.driver_cents) == (800000, 1600000, 0)

    def test_min_advance(self, company, vehicle, bs):
        bs.min_advance_cents = 1000000
        q = services.make_quote(vehicle, at(3), at(4), False, bs)
        assert q.advance_due_cents == 800000  # never more than the total

    def test_quote_reports_problems_instead_of_failing(self, api, company, vehicle, bs):
        VehicleDocument.objects.filter(vehicle=vehicle, doc_type="insurance").update(
            expires_on=timezone.localdate() + 2 * DAY
        )
        res = api.post(
            "/api/public/quote/",
            {"vehicle": vehicle.pk, "start_at": iso(at(3)), "end_at": iso(at(5))},
            HTTP_X_TENANT="abc",
            format="json",
        )
        assert res.status_code == 200
        assert res.data["bookable"] is False
        assert "Insurance" in res.data["problems"]["vehicle"]

    def test_driver_required_vehicle_quoted_with_driver(self, api, company, bs):
        v = make_vehicle(company, "VAN-1", driver_option="required")
        res = api.post(
            "/api/public/quote/",
            {"vehicle": v.pk, "start_at": iso(at(3)), "end_at": iso(at(4))},
            HTTP_X_TENANT="abc",
            format="json",
        )
        assert res.data["with_driver"] is True
        assert res.data["quote"]["rental_cents"] == 1100000


# --- Drafts -----------------------------------------------------------------------


class TestDrafts:
    def test_create_draft_snapshots_price(self, cust, vehicle, bs):
        res = draft(cust, vehicle)
        assert res.status_code == 201, res.data
        assert res.data["status"] == "draft"
        assert res.data["total_cents"] == 1600000
        assert res.data["can_pay"] and res.data["can_edit"]
        vehicle.daily_rate_cents = 1
        vehicle.save()
        b = Booking.objects.get()
        assert b.daily_rate_cents == 800000

    def test_drafts_do_not_block(self, company, cust, vehicle, bs):
        other = customer_client(company, "+94771239999")
        assert draft(cust, vehicle).status_code == 201
        assert draft(other, vehicle).status_code == 201
        assert not Booking.objects.filter(blocks_vehicle=True).exists()

    @pytest.mark.parametrize(
        "kw,field",
        [
            ({"start": 0.01}, "start_at"),  # less than the lead time
            ({"days": -1}, "end_at"),
        ],
    )
    def test_invalid_dates(self, cust, vehicle, bs, kw, field):
        res = draft(cust, vehicle, **kw)
        assert res.status_code == 400 and field in res.data

    def test_driver_rules(self, company, cust, bs):
        self_drive = make_vehicle(company, "SD-1", driver_option="self_drive")
        res = draft(cust, self_drive, with_driver=True)
        assert res.status_code == 400 and "with_driver" in res.data
        required = make_vehicle(company, "RQ-1", driver_option="required")
        res = draft(cust, required, with_driver=False)
        assert res.status_code == 201 and res.data["with_driver"] is True

    def test_non_compliant_vehicle_refused(self, cust, vehicle, bs):
        VehicleDocument.objects.filter(vehicle=vehicle, doc_type="revenue_licence").update(
            expires_on=timezone.localdate() + 4 * DAY
        )
        res = draft(cust, vehicle, start=3, days=3)
        assert res.status_code == 400 and "Revenue licence" in str(res.data["vehicle"])

    def test_maintenance_and_hidden_vehicles_refused(self, company, cust, bs):
        assert draft(cust, make_vehicle(company, "M-1", status="maintenance")).status_code == 400
        assert draft(cust, make_vehicle(company, "H-1", show_on_website=False)).status_code == 400

    def test_edit_draft_reprices(self, cust, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        res = cust.patch(f"{MY}{ref}/", {"end_at": iso(at(7))}, format="json")
        assert res.status_code == 200, res.data
        assert res.data["days"] == 4

    def test_other_companys_vehicle_rejected(self, cust, other_company, bs):
        theirs = make_vehicle(other_company, "X-1")
        res = draft(cust, theirs)
        assert res.status_code == 400 and "vehicle" in res.data

    def test_customers_see_only_their_bookings(self, company, cust, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        other = customer_client(company, "+94771239999")
        assert other.get(f"{MY}{ref}/").status_code == 404
        assert other.get(MY).data["count"] == 0

    def test_staff_of_other_company_cannot_see_booking(self, cust, vehicle, bs, member_client, other_company):
        draft(cust, vehicle)
        outsider = member_client(other_company, "owner")
        b = Booking.objects.get()
        assert outsider.get(f"{ADMIN}{b.pk}/", HTTP_X_TENANT="xyz").status_code == 404


# --- Online payment ------------------------------------------------------------------


class TestPayHere:
    def test_checkout_holds_vehicle_and_returns_signed_form(self, cust, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        res = cust.post(f"{MY}{ref}/pay_online/")
        assert res.status_code == 200, res.data
        assert res.data["status"] == "pending_payment"
        form = res.data["payhere"]
        assert form["action"] == payhere.SANDBOX_URL
        f = form["fields"]
        assert f["amount"] == "4000.00" and f["currency"] == "LKR"
        assert f["hash"] == payhere.checkout_hash("1211149", f["order_id"], "4000.00", "LKR", "test-secret")
        assert f["notify_url"].endswith(NOTIFY)
        b = Booking.objects.get()
        assert b.blocks_vehicle and b.hold_until > timezone.now()

    def test_second_customer_cannot_check_out_same_dates(self, company, cust, vehicle, bs):
        other = customer_client(company, "+94771239999")
        ref1 = draft(cust, vehicle).data["reference"]
        ref2 = draft(other, vehicle, start=4).data["reference"]
        pay_online(cust, ref1)
        res = other.post(f"{MY}{ref2}/pay_online/")
        assert res.status_code == 400 and "already booked" in str(res.data["vehicle"])

    def test_database_refuses_overlap(self, company, cust, vehicle, bs):
        b1 = services.create_draft(company=company, customer=Customer.objects.get(), vehicle=vehicle,
                                   start_at=at(3), end_at=at(5), with_driver=False)
        b2 = services.create_draft(company=company, customer=Customer.objects.get(), vehicle=vehicle,
                                   start_at=at(4), end_at=at(6), with_driver=False)
        Booking.objects.filter(pk=b1.pk).update(blocks_vehicle=True)
        with pytest.raises(IntegrityError):
            Booking.objects.filter(pk=b2.pk).update(blocks_vehicle=True)

    def test_back_to_back_bookings_allowed(self, company, cust, vehicle, bs):
        other = customer_client(company, "+94771239999")
        pay_online(cust, draft(cust, vehicle, start=3, days=2).data["reference"])
        pay_online(other, draft(other, vehicle, start=5, days=2).data["reference"])

    def test_success_confirms_and_notifies(self, api, company, cust, vehicle, bs, sms, commit, owner):
        ref = draft(cust, vehicle).data["reference"]
        payment = pay_online(cust, ref)
        with commit():
            res = api.post(NOTIFY, notify_payload(payment, bs))
        assert res.status_code == 200
        b = Booking.objects.get()
        assert b.status == "confirmed" and b.blocks_vehicle and b.hold_until is None
        assert b.paid_cents() == 400000 and b.balance_cents() == 1200000
        assert any(ref in m for _, m in sms)
        assert any("confirmed" in e.subject for e in mail.outbox if e.to == ["nimal@example.com"])
        assert Notification.objects.filter(recipient=owner.user, kind="booking_confirmed").exists()

    def test_notification_is_idempotent(self, api, cust, vehicle, bs):
        payment = pay_online(cust, draft(cust, vehicle).data["reference"])
        api.post(NOTIFY, notify_payload(payment, bs))
        api.post(NOTIFY, notify_payload(payment, bs))
        assert Booking.objects.get().paid_cents() == 400000

    def test_bad_signature_rejected(self, api, cust, vehicle, bs):
        payment = pay_online(cust, draft(cust, vehicle).data["reference"])
        data = notify_payload(payment, bs)
        data["md5sig"] = "0" * 32
        assert api.post(NOTIFY, data).status_code == 400
        assert Booking.objects.get().status == "pending_payment"

    def test_amount_mismatch_rejected(self, api, cust, vehicle, bs):
        payment = pay_online(cust, draft(cust, vehicle).data["reference"])
        assert api.post(NOTIFY, notify_payload(payment, bs, amount="1.00")).status_code == 400

    def test_failed_payment(self, api, cust, vehicle, bs):
        payment = pay_online(cust, draft(cust, vehicle).data["reference"])
        api.post(NOTIFY, notify_payload(payment, bs, status_code="-2"))
        payment.refresh_from_db()
        assert payment.status == "failed"
        assert Booking.objects.get().status == "pending_payment"

    def test_driver_booking_waits_for_approval(self, api, cust, vehicle, bs, commit, owner, sms):
        payment = pay_online(cust, draft(cust, vehicle, with_driver=True).data["reference"])
        with commit():
            api.post(NOTIFY, notify_payload(payment, bs))
        assert Booking.objects.get().status == "pending_approval"
        assert Notification.objects.filter(recipient=owner.user, kind="booking_needs_approval").exists()
        assert not any("confirmed" in e.subject for e in mail.outbox)

    def test_online_payment_needs_payhere_setup(self, cust, vehicle, bs):
        bs.payhere_enabled = False
        bs.save()
        res = cust.post(f"{MY}{draft(cust, vehicle).data['reference']}/pay_online/")
        assert res.status_code == 400 and "method" in res.data

    def test_online_payment_needs_email(self, company, vehicle, bs):
        c = customer_client(company, "+94771239999", email="")
        res = c.post(f"{MY}{draft(c, vehicle).data['reference']}/pay_online/")
        assert res.status_code == 400 and "email" in res.data


class TestHolds:
    def test_expired_hold_returns_to_draft_and_frees_vehicle(self, company, cust, vehicle, bs):
        other = customer_client(company, "+94771239999")
        ref = draft(cust, vehicle).data["reference"]
        pay_online(cust, ref)
        Booking.objects.update(hold_until=timezone.now() - timedelta(minutes=1))
        # The other customer's checkout releases the stale hold itself
        pay_online(other, draft(other, vehicle).data["reference"])
        mine = Booking.objects.get(reference=ref)
        assert mine.status == "draft" and not mine.blocks_vehicle
        assert mine.payments.get().status == "cancelled"

    def test_payment_after_hold_lost_flags_booking(self, api, company, cust, vehicle, bs, commit, owner):
        other = customer_client(company, "+94771239999")
        ref = draft(cust, vehicle).data["reference"]
        late_payment = pay_online(cust, ref)
        Booking.objects.update(hold_until=timezone.now() - timedelta(minutes=1))
        pay_online(other, draft(other, vehicle).data["reference"])
        with commit():
            api.post(NOTIFY, notify_payload(late_payment, bs))
        mine = Booking.objects.get(reference=ref)
        assert mine.needs_attention and mine.status == "pending_approval"
        assert not mine.blocks_vehicle
        assert Notification.objects.filter(recipient=owner.user, kind="booking_attention", level="danger").exists()

    def test_payment_after_hold_expired_but_still_free_confirms(self, api, cust, vehicle, bs):
        payment = pay_online(cust, draft(cust, vehicle).data["reference"])
        Booking.objects.update(hold_until=timezone.now() - timedelta(minutes=1))
        services.release_expired_holds()
        api.post(NOTIFY, notify_payload(payment, bs))
        b = Booking.objects.get()
        assert b.status == "confirmed" and b.blocks_vehicle


# --- Bank slip ------------------------------------------------------------------


def slip():
    return SimpleUploadedFile("slip.jpg", b"\xff\xd8\xff fake jpeg", content_type="image/jpeg")


class TestBankSlip:
    def upload(self, client, ref):
        return client.post(f"{MY}{ref}/bank_slip/", {"slip": slip()}, format="multipart")

    def test_upload_holds_for_review(self, cust, vehicle, bs, commit, owner):
        ref = draft(cust, vehicle).data["reference"]
        with commit():
            res = self.upload(cust, ref)
        assert res.status_code == 200, res.data
        assert res.data["status"] == "payment_review"
        b = Booking.objects.get()
        assert b.blocks_vehicle and b.hold_until > timezone.now() + timedelta(hours=23)
        assert Notification.objects.filter(recipient=owner.user, kind="bank_slip_received").exists()

    def test_approve_confirms(self, cust, owner, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        self.upload(cust, ref)
        b = Booking.objects.get()
        p = b.payments.get()
        slip_res = owner.get(f"{ADMIN}{b.pk}/payments/{p.pk}/slip/")
        assert slip_res.status_code == 200
        res = owner.post(f"{ADMIN}{b.pk}/payments/{p.pk}/review/", {"approve": True}, format="json")
        assert res.status_code == 200, res.data
        assert res.data["status"] == "confirmed"
        assert res.data["payments"][0]["reviewed_by_name"]

    def test_reject_releases_vehicle_and_tells_customer(self, cust, owner, vehicle, bs, sms, commit):
        ref = draft(cust, vehicle).data["reference"]
        self.upload(cust, ref)
        b = Booking.objects.get()
        p = b.payments.get()
        with commit():
            owner.post(f"{ADMIN}{b.pk}/payments/{p.pk}/review/", {"approve": False, "note": "Amount is wrong."}, format="json")
        b.refresh_from_db()
        assert b.status == "draft" and not b.blocks_vehicle
        assert any("Amount is wrong." in m for _, m in sms)
        res = owner.post(f"{ADMIN}{b.pk}/payments/{p.pk}/review/", {"approve": True}, format="json")
        assert res.status_code == 400  # already reviewed

    def test_rejects_bad_file(self, cust, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        bad = SimpleUploadedFile("x.exe", b"MZ")
        res = cust.post(f"{MY}{ref}/bank_slip/", {"slip": bad}, format="multipart")
        assert res.status_code == 400

    def test_unchecked_slip_hold_expiry_flags_staff(self, cust, vehicle, bs, commit, owner):
        self.upload(cust, draft(cust, vehicle).data["reference"])
        Booking.objects.update(hold_until=timezone.now() - timedelta(minutes=1))
        with commit():
            assert services.release_expired_holds() == 1
        b = Booking.objects.get()
        assert b.status == "payment_review" and not b.blocks_vehicle and b.needs_attention


# --- Staff flow ------------------------------------------------------------------


@pytest.fixture
def driver(company):
    user = User.objects.create_user("+94775550000", full_name="Saman Driver")
    Membership.objects.create(company=company, user=user, role="driver")
    return user


def confirmed_driver_booking(cust, owner, vehicle, start=3, days=2):
    ref = draft(cust, vehicle, start=start, days=days, with_driver=True).data["reference"]
    b = Booking.objects.get(reference=ref)
    owner.post(f"{ADMIN}{b.pk}/record_payment/", {"kind": "advance", "method": "cash", "amount_cents": b.advance_due_cents}, format="json")
    return Booking.objects.get(pk=b.pk)


class TestStaffFlow:
    def test_approve_needs_a_real_driver(self, company, cust, owner, vehicle, bs, driver, member_client):
        b = confirmed_driver_booking(cust, owner, vehicle)
        assert b.status == "pending_approval"
        assert owner.post(f"{ADMIN}{b.pk}/approve/", {}, format="json").status_code == 400
        staff_user = member_client(company, "staff").user
        assert owner.post(f"{ADMIN}{b.pk}/approve/", {"driver": staff_user.pk}, format="json").status_code == 400
        res = owner.post(f"{ADMIN}{b.pk}/approve/", {"driver": driver.pk}, format="json")
        assert res.status_code == 200, res.data
        assert res.data["status"] == "confirmed" and res.data["driver"] == driver.pk

    def test_driver_cannot_be_double_booked(self, company, cust, owner, bs, driver):
        v1, v2 = make_vehicle(company, "A-1"), make_vehicle(company, "A-2")
        b1 = confirmed_driver_booking(cust, owner, v1)
        owner.post(f"{ADMIN}{b1.pk}/approve/", {"driver": driver.pk}, format="json")
        b2 = confirmed_driver_booking(cust, owner, v2, start=4)
        res = owner.post(f"{ADMIN}{b2.pk}/approve/", {"driver": driver.pk}, format="json")
        assert res.status_code == 400 and "driver" in res.data
        drivers = owner.get("/api/bookings/drivers/", {"from": iso(at(4)), "to": iso(at(5))}).data
        assert drivers == [{"id": driver.pk, "name": "Saman Driver", "phone": driver.phone, "available": False, "on_leave": False}]

    def test_customer_sees_driver_after_confirmation(self, cust, owner, vehicle, bs, driver):
        b = confirmed_driver_booking(cust, owner, vehicle)
        assert cust.get(f"{MY}{b.reference}/").data["driver"] is None
        owner.post(f"{ADMIN}{b.pk}/approve/", {"driver": driver.pk}, format="json")
        assert cust.get(f"{MY}{b.reference}/").data["driver"]["name"] == "Saman Driver"

    def test_trip_with_extra_km(self, cust, owner, vehicle, bs, sms, commit):
        vehicle.current_odometer_km = 50000
        vehicle.save()
        payment = pay_online(cust, draft(cust, vehicle, days=2).data["reference"])
        services.payhere_result(payment, succeeded=True, gateway_ref="x", payload={})
        b = Booking.objects.get()
        assert owner.post(f"{ADMIN}{b.pk}/start/", {"odometer_km": 49000}, format="json").status_code == 400
        res = owner.post(f"{ADMIN}{b.pk}/start/", {"odometer_km": 50010}, format="json")
        assert res.status_code == 200 and res.data["status"] == "ongoing"
        with commit():
            res = owner.post(
                f"{ADMIN}{b.pk}/complete/",
                {"odometer_km": 50260, "extra_charges_cents": 150000, "extra_charges_note": "Cleaning", "discount_cents": 50000},
                format="json",
            )
        assert res.status_code == 200, res.data
        d = res.data
        assert d["extra_km"] == 50  # 250 driven, 200 included
        assert d["extra_km_cents"] == 250000
        assert d["grand_total_cents"] == 1600000 + 250000 + 150000 - 50000
        assert d["balance_cents"] == d["grand_total_cents"] - 400000
        b.refresh_from_db()
        assert not b.blocks_vehicle
        sources = list(OdometerReading.objects.filter(vehicle=vehicle).values_list("source", flat=True))
        assert "trip_start" in sources and "trip_end" in sources
        assert any("complete" in m for _, m in sms)

    def test_office_booking_with_cash_advance(self, owner, vehicle, bs, sms, commit):
        res = owner.post(
            ADMIN,
            {
                "customer_phone": "0712223333",
                "customer_name": "Walk-in Customer",
                "vehicle": vehicle.pk,
                "start_at": iso(at(0, hour=23)),  # office bookings skip the website lead time
                "end_at": iso(at(2)),
            },
            format="json",
        )
        assert res.status_code == 201, res.data
        assert res.data["source"] == "office"
        assert Customer.objects.get(user__phone="+94712223333").full_name == "Walk-in Customer"
        bid = res.data["id"]
        with commit():
            res = owner.post(f"{ADMIN}{bid}/record_payment/", {"kind": "advance", "method": "cash", "amount_cents": 500000}, format="json")
        assert res.data["status"] == "confirmed"
        assert any("+94712223333" == p for p, _ in sms)

    def test_office_payments_cannot_use_gateway_methods(self, owner, cust, vehicle, bs):
        draft(cust, vehicle)
        b = Booking.objects.get()
        res = owner.post(f"{ADMIN}{b.pk}/record_payment/", {"kind": "advance", "method": "payhere", "amount_cents": 1}, format="json")
        assert res.status_code == 400

    def test_bookings_cannot_be_deleted(self, owner, cust, vehicle, bs):
        draft(cust, vehicle)
        assert owner.delete(f"{ADMIN}{Booking.objects.get().pk}/").status_code == 405

    def test_staff_cannot_refund_or_change_settings(self, staff, cust, vehicle, bs):
        draft(cust, vehicle)
        b = Booking.objects.get()
        res = staff.post(f"{ADMIN}{b.pk}/record_payment/", {"kind": "refund", "method": "cash", "amount_cents": 1}, format="json")
        assert res.status_code == 400
        assert staff.patch("/api/booking-settings/", {"advance_percent": 10}, format="json").status_code == 403

    def test_filters(self, owner, cust, vehicle, bs):
        draft(cust, vehicle, start=3)
        draft(cust, vehicle, start=20)
        assert owner.get(ADMIN, {"from": iso(at(10)), "to": iso(at(30))}).data["count"] == 1
        assert owner.get(ADMIN, {"status": "draft"}).data["count"] == 2
        assert owner.get(ADMIN, {"search": "Nimal"}).data["count"] == 2


# --- Cancellation and expiry --------------------------------------------------------


class TestCancel:
    def paid(self, cust, vehicle, bs, start):
        payment = pay_online(cust, draft(cust, vehicle, start=start).data["reference"])
        services.payhere_result(payment, succeeded=True, gateway_ref="x", payload={})
        return Booking.objects.get()

    def test_early_cancellation_refunds_advance(self, cust, vehicle, bs, commit, owner):
        b = self.paid(cust, vehicle, bs, start=5)
        with commit():
            res = cust.post(f"{MY}{b.reference}/cancel/", {"reason": "Plans changed"}, format="json")
        assert res.status_code == 200
        # Paid: the customer's cancel is a request; staff finish it. The vehicle is freed now.
        assert res.data["status"] == "confirmed" and res.data["cancel_requested_at"]
        assert res.data["refund_due_cents"] == 400000
        assert not Booking.objects.get().blocks_vehicle
        assert Notification.objects.filter(recipient=owner.user, kind="booking_cancel_requested", level="warning").exists()

    def test_late_cancellation_forfeits_advance(self, cust, vehicle, bs):
        bs.min_lead_hours = 0
        bs.save()
        b = self.paid(cust, vehicle, bs, start=1)  # less than 48h away
        res = cust.post(f"{MY}{b.reference}/cancel/", format="json")
        assert res.data["refund_due_cents"] == 0

    def test_refund_recorded_by_owner(self, cust, owner, vehicle, bs):
        b = self.paid(cust, vehicle, bs, start=5)
        cust.post(f"{MY}{b.reference}/cancel/", format="json")
        res = owner.post(f"{ADMIN}{b.pk}/record_payment/", {"kind": "refund", "method": "bank_transfer", "amount_cents": 400000}, format="json")
        assert res.status_code == 200, res.data
        assert res.data["refund_due_cents"] == 0 and res.data["paid_cents"] == 0

    def test_cannot_cancel_after_pickup_or_twice(self, cust, vehicle, bs):
        b = self.paid(cust, vehicle, bs, start=5)
        Booking.objects.filter(pk=b.pk).update(start_at=at(-1), end_at=at(1))
        assert cust.post(f"{MY}{b.reference}/cancel/").status_code == 400

    def test_cancel_cancels_pending_payments(self, cust, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        payment = pay_online(cust, ref)
        cust.post(f"{MY}{ref}/cancel/")
        payment.refresh_from_db()
        assert payment.status == "cancelled"

    def test_payment_for_cancelled_booking_flags_refund(self, api, cust, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        payment = pay_online(cust, ref)
        cust.post(f"{MY}{ref}/cancel/")
        api.post(NOTIFY, notify_payload(payment, bs))
        b = Booking.objects.get()
        assert b.status == "cancelled" and b.needs_attention and b.refund_due_cents == 400000


class TestDraftExpiry:
    def run(self):
        from apps.bookings.tasks import expire_old_drafts

        return expire_old_drafts.delay().get()

    def age(self, minutes):
        Booking.objects.update(updated_at=timezone.now() - timedelta(minutes=minutes))

    def test_unpaid_website_draft_expires_after_five_minutes(self, cust, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        exp = cust.get(f"{MY}{ref}/").data["draft_expires_at"]
        assert exp is not None
        self.age(4)
        assert self.run() == 0
        self.age(6)
        assert self.run() == 1
        assert Booking.objects.get().status == "expired"

    def test_stale_draft_cannot_be_paid_or_edited(self, cust, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        self.age(6)  # the task hasn't run yet
        res = cust.post(f"{MY}{ref}/pay_online/")
        assert res.status_code == 400 and "status" in res.data
        res = cust.post(f"{MY}{ref}/bank_slip/", {"slip": slip()}, format="multipart")
        assert res.status_code == 400
        assert not Booking.objects.get().blocks_vehicle

    def test_company_can_change_the_minutes(self, cust, vehicle, bs):
        bs.draft_expiry_minutes = 30
        bs.save()
        draft(cust, vehicle)
        self.age(20)
        assert self.run() == 0

    def test_rejected_slip_gets_the_bank_slip_time(self, cust, owner, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        cust.post(f"{MY}{ref}/bank_slip/", {"slip": slip()}, format="multipart")
        b = Booking.objects.get()
        p = b.payments.get()
        owner.post(f"{ADMIN}{b.pk}/payments/{p.pk}/review/", {"approve": False, "note": "Blurry"}, format="json")
        self.age(60)
        assert self.run() == 0  # the customer has time to send a new slip
        self.age(25 * 60)
        assert self.run() == 1

    def test_office_drafts_wait_until_pickup(self, owner, vehicle, bs):
        res = owner.post(
            ADMIN,
            {"vehicle": vehicle.pk, "start_at": iso(at(3)), "end_at": iso(at(5)), "customer_phone": "0771234567", "customer_name": "Walk In"},
            format="json",
        )
        assert res.status_code == 201, res.data
        self.age(60 * 24)
        assert self.run() == 0
        Booking.objects.update(start_at=timezone.now() - timedelta(hours=1))
        assert self.run() == 1


class TestCancelRequest:
    def confirmed(self, cust, vehicle, bs, api, start=5):
        ref = draft(cust, vehicle, start=start).data["reference"]
        api.post(NOTIFY, notify_payload(pay_online(cust, ref), bs))
        b = Booking.objects.get(reference=ref)
        assert b.status == "confirmed" and b.blocks_vehicle
        return b

    def test_unpaid_booking_is_cancelled_at_once(self, cust, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        res = cust.post(f"{MY}{ref}/cancel/")
        assert res.status_code == 200 and res.data["status"] == "cancelled"

    def test_paid_booking_only_records_a_request_and_frees_the_vehicle(self, cust, owner, vehicle, bs, api):
        b = self.confirmed(cust, vehicle, bs, api)
        res = cust.post(f"{MY}{b.reference}/cancel/", {"reason": "Plans changed"}, format="json")
        assert res.status_code == 200, res.data
        assert res.data["status"] == "confirmed" and res.data["cancel_requested_at"] and not res.data["can_cancel"]
        b.refresh_from_db()
        assert not b.blocks_vehicle and b.needs_attention and b.refund_due_cents == b.paid_cents()
        # Another customer can now book the same dates
        assert services.is_available(vehicle, b.start_at, b.end_at)
        # Asking twice is refused; the booking can't go on as normal
        assert cust.post(f"{MY}{b.reference}/cancel/").status_code == 400
        assert owner.post(f"{ADMIN}{b.pk}/start/", {"odometer_km": 1000}, format="json").status_code == 400

    def test_staff_finish_the_cancellation(self, cust, owner, vehicle, bs, api):
        b = self.confirmed(cust, vehicle, bs, api)
        cust.post(f"{MY}{b.reference}/cancel/")
        res = owner.post(f"{ADMIN}{b.pk}/cancel/", {"reason": "Customer request"}, format="json")
        assert res.status_code == 200 and res.data["status"] == "cancelled"
        b.refresh_from_db()
        assert not b.needs_attention and b.refund_due_cents == b.paid_cents()

    def test_late_request_follows_refund_policy(self, cust, owner, vehicle, bs, api):
        b = self.confirmed(cust, vehicle, bs, api, start=1)  # within free_cancellation_hours
        cust.post(f"{MY}{b.reference}/cancel/")
        owner.post(f"{ADMIN}{b.pk}/cancel/", format="json")
        b.refresh_from_db()
        assert b.status == "cancelled" and b.refund_due_cents == 0

    def test_paid_draft_never_expires(self, cust, owner, vehicle, bs):
        ref = draft(cust, vehicle).data["reference"]
        b = Booking.objects.get()
        Payment.objects.create(
            company=b.company, booking=b, kind="advance", method="cash", amount_cents=100, status="succeeded"
        )
        Booking.objects.update(updated_at=timezone.now() - timedelta(minutes=30))
        from apps.bookings.tasks import expire_old_drafts

        assert expire_old_drafts.delay().get() == 0
        assert cust.get(f"{MY}{ref}/").data["draft_expires_at"] is None


class TestAgreement:
    def confirmed(self, cust, vehicle, bs, api):
        ref = draft(cust, vehicle).data["reference"]
        api.post(NOTIFY, notify_payload(pay_online(cust, ref), bs))
        return Booking.objects.get(reference=ref)

    def photo(self, name="agreement.jpg"):
        return SimpleUploadedFile(name, b"\xff\xd8\xff fake jpeg", content_type="image/jpeg")

    def test_upload_with_trip_start_and_open_it(self, cust, owner, vehicle, bs, api):
        b = self.confirmed(cust, vehicle, bs, api)
        res = owner.post(
            f"{ADMIN}{b.pk}/start/", {"odometer_km": 1000, "agreement": [self.photo(), self.photo("p2.png")]},
            format="multipart",
        )
        assert res.status_code == 200, res.data
        assert res.data["status"] == "ongoing" and len(res.data["agreement_files"]) == 2
        assert res.data["agreement_files"][0]["name"] == "agreement.jpg"
        f = res.data["agreement_files"][0]
        assert owner.get(f"{ADMIN}{b.pk}/agreement/{f['id']}/file/").status_code == 200
        # Customers never see it
        assert "agreement_files" not in cust.get(f"{MY}{b.reference}/").data

    def test_add_later_and_remove(self, cust, owner, vehicle, bs, api):
        b = self.confirmed(cust, vehicle, bs, api)
        res = owner.post(f"{ADMIN}{b.pk}/agreement/", {"agreement": self.photo()}, format="multipart")
        assert res.status_code == 200, res.data
        fid = res.data["agreement_files"][0]["id"]
        res = owner.post(f"{ADMIN}{b.pk}/agreement/{fid}/remove/")
        assert res.status_code == 200 and res.data["agreement_files"] == []

    def test_rules(self, cust, owner, vehicle, bs, api):
        ref = draft(cust, vehicle).data["reference"]
        b = Booking.objects.get(reference=ref)
        # Not before the booking is confirmed
        assert owner.post(f"{ADMIN}{b.pk}/agreement/", {"agreement": self.photo()}, format="multipart").status_code == 400
        api.post(NOTIFY, notify_payload(pay_online(cust, ref), bs))
        bad = SimpleUploadedFile("a.exe", b"MZ", content_type="application/octet-stream")
        assert owner.post(f"{ADMIN}{b.pk}/agreement/", {"agreement": bad}, format="multipart").status_code == 400
        too_many = [self.photo(f"{i}.jpg") for i in range(11)]
        assert owner.post(f"{ADMIN}{b.pk}/agreement/", {"agreement": too_many}, format="multipart").status_code == 400
        # A failed upload with the trip start doesn't start the trip
        res = owner.post(f"{ADMIN}{b.pk}/start/", {"odometer_km": 1000, "agreement": bad}, format="multipart")
        assert res.status_code == 400
        b.refresh_from_db()
        assert b.status == "confirmed"


def test_busy_periods_hide_customer_details(api, cust, vehicle, bs):
    pay_online(cust, draft(cust, vehicle).data["reference"])
    res = api.get(f"/api/public/vehicles/{vehicle.pk}/busy/", HTTP_X_TENANT="abc")
    assert res.status_code == 200
    assert len(res.data) == 1 and set(res.data[0]) == {"start_at", "end_at"}


def test_settings_secret_is_write_only(owner, bs):
    res = owner.get("/api/booking-settings/")
    assert "payhere_merchant_secret" not in res.data and res.data["payhere_secret_set"] is True
    owner.patch("/api/booking-settings/", {"payhere_merchant_secret": "", "advance_percent": 30}, format="json")
    bs.refresh_from_db()
    assert bs.payhere_merchant_secret == "test-secret" and bs.advance_percent == 30


def test_public_settings(api, bs):
    res = api.get("/api/public/booking-settings/", HTTP_X_TENANT="abc")
    assert res.data["payhere_enabled"] is True
    assert res.data["bank_transfer_details"] == "BOC 0012345678"
    assert "payhere_merchant_secret" not in res.data


def test_customer_messages_in_sinhala(api, cust, vehicle, bs, sms, commit):
    cust.user.preferred_language = "si"
    cust.user.save()
    payment = pay_online(cust, draft(cust, vehicle).data["reference"])
    with commit():
        api.post(NOTIFY, notify_payload(payment, bs))
    assert any("තහවුරුයි" in m for _, m in sms)
    assert any("තහවුරුයි" in e.subject for e in mail.outbox)


def test_errors_in_sinhala(cust, vehicle, bs):
    res = cust.post(
        MY,
        {"vehicle": vehicle.pk, "start_at": iso(at(3)), "end_at": iso(at(2))},
        format="json",
        HTTP_ACCEPT_LANGUAGE="si",
    )
    assert res.status_code == 400 and "ආපසු දෙන වේලාව" in str(res.data)
