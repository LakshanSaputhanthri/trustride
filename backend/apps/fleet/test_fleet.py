from datetime import timedelta

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.utils import timezone

from apps.fleet.models import (
    OdometerReading,
    PartnerAgreement,
    PartnerOwner,
    ServiceRecord,
    Vehicle,
    VehicleDocument,
)
from apps.fleet.services import document_bucket, send_company_fleet_alerts
from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db

V = "/api/fleet/vehicles/"
TODAY = timezone.localdate


def make_vehicle(company, reg="WP CAB-1234", **kw):
    defaults = dict(
        make="Toyota", model="Axio", daily_rate_cents=800000, daily_rate_with_driver_cents=1100000, km_limit_per_day=100
    )
    defaults.update(kw)
    return Vehicle.objects.create(company=company, registration_no=reg, **defaults)


def add_doc(vehicle, doc_type="insurance", days=200, **kw):
    return VehicleDocument.objects.create(
        company=vehicle.company,
        vehicle=vehicle,
        doc_type=doc_type,
        expires_on=TODAY() + timedelta(days=days) if days is not None else None,
        **kw,
    )


def pdf(name="policy.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4 test", content_type="application/pdf")


# --- Vehicles -------------------------------------------------------------------


class TestVehicles:
    def test_create_normalises_registration_and_logs_initial_odometer(self, owner):
        res = owner.post(
            V,
            {
                "registration_no": "wp  cab-1234",
                "make": "Toyota",
                "model": "Axio",
                "daily_rate_cents": 800000,
                "daily_rate_with_driver_cents": 1100000,
                "km_limit_per_day": 100,
                "extra_km_rate_cents": 5000,
                "current_odometer_km": 45200,
            },
            format="json",
        )
        assert res.status_code == 201, res.data
        assert res.data["registration_no"] == "WP CAB-1234"
        assert res.data["current_odometer_km"] == 45200
        assert res.data["compliance_problems"] == ["insurance:missing", "revenue_licence:missing"]
        reading = OdometerReading.objects.get()
        assert reading.reading_km == 45200 and reading.recorded_by == owner.user

    def test_duplicate_registration_rejected_within_company_only(self, owner, other_company):
        make_vehicle(other_company, "WP CAB-1234")
        body = {"registration_no": "WP CAB-1234", "make": "T", "model": "A", "daily_rate_cents": 1, "driver_option": "self_drive"}
        assert owner.post(V, body, format="json").status_code == 201
        res = owner.post(V, {**body, "registration_no": "wp cab-1234"}, format="json")
        assert res.status_code == 400
        assert "registration_no" in res.data

    def test_each_driver_option_needs_its_own_daily_rate(self, owner, company):
        base = {"make": "T", "model": "A"}
        res = owner.post(V, {**base, "registration_no": "R-1", "driver_option": "optional", "daily_rate_cents": 800000}, format="json")
        assert res.status_code == 400 and "daily_rate_with_driver_cents" in res.data
        res = owner.post(V, {**base, "registration_no": "R-2", "driver_option": "self_drive"}, format="json")
        assert res.status_code == 400 and "daily_rate_cents" in res.data
        res = owner.post(
            V, {**base, "registration_no": "R-3", "driver_option": "required", "daily_rate_with_driver_cents": 1500000}, format="json"
        )
        assert res.status_code == 201, res.data
        # Switching it to "with or without" now needs the self-drive rate too.
        res = owner.patch(f"{V}{res.data['id']}/", {"driver_option": "optional"}, format="json")
        assert res.status_code == 400 and "daily_rate_cents" in res.data

    def test_odometer_cannot_be_edited_directly(self, owner, company):
        v = make_vehicle(company)
        res = owner.patch(f"{V}{v.pk}/", {"current_odometer_km": 99}, format="json")
        assert res.status_code == 400

    def test_filters_and_search(self, owner, company):
        make_vehicle(company, "AAA-1111", category="van")
        make_vehicle(company, "BBB-2222", make="Nissan")
        assert owner.get(V, {"category": "van"}).data["count"] == 1
        assert owner.get(V, {"search": "nissan"}).data["count"] == 1


class TestIsolationAndRoles:
    def test_cannot_see_or_touch_other_companys_vehicles(self, owner, other_company):
        theirs = make_vehicle(other_company)
        assert owner.get(V).data["count"] == 0
        assert owner.get(f"{V}{theirs.pk}/").status_code == 404
        assert owner.patch(f"{V}{theirs.pk}/", {"make": "x"}, format="json").status_code == 404
        assert owner.delete(f"{V}{theirs.pk}/").status_code == 404

    def test_cannot_attach_records_to_other_companys_vehicle(self, owner, other_company):
        theirs = make_vehicle(other_company)
        res = owner.post(
            "/api/fleet/documents/",
            {"vehicle": theirs.pk, "doc_type": "insurance", "expires_on": "2030-01-01"},
            format="json",
        )
        assert res.status_code == 400
        assert "vehicle" in res.data
        res = owner.post("/api/fleet/odometer/", {"vehicle": theirs.pk, "reading_km": 5}, format="json")
        assert res.status_code == 400

    def test_membership_in_other_company_does_not_grant_access(self, member_client, company, other_company):
        client = member_client(other_company, "owner")
        client.credentials(HTTP_AUTHORIZATION=client._credentials["HTTP_AUTHORIZATION"], HTTP_X_TENANT="abc")
        assert client.get(V).status_code == 403

    def test_staff_can_edit_but_not_delete(self, staff, company):
        v = make_vehicle(company)
        assert staff.patch(f"{V}{v.pk}/", {"color": "White"}, format="json").status_code == 200
        assert staff.delete(f"{V}{v.pk}/").status_code == 403

    def test_owner_can_delete(self, owner, company):
        v = make_vehicle(company)
        assert owner.delete(f"{V}{v.pk}/").status_code == 204

    def test_driver_has_no_fleet_access(self, member_client, company):
        driver = member_client(company, "driver")
        assert driver.get(V).status_code == 403

    def test_anonymous_rejected(self, api, company):
        assert api.get(V, HTTP_X_TENANT="abc").status_code == 401


# --- Odometer -------------------------------------------------------------------


class TestOdometer:
    URL = "/api/fleet/odometer/"

    def test_reading_moves_odometer_forward(self, staff, company):
        v = make_vehicle(company, current_odometer_km=1000)
        assert staff.post(self.URL, {"vehicle": v.pk, "reading_km": 1500}, format="json").status_code == 201
        v.refresh_from_db()
        assert v.current_odometer_km == 1500

    def test_lower_reading_rejected(self, staff, company):
        v = make_vehicle(company, current_odometer_km=1000)
        res = staff.post(self.URL, {"vehicle": v.pk, "reading_km": 900}, format="json")
        assert res.status_code == 400
        assert "reading_km" in res.data

    def test_only_admins_can_correct(self, staff, owner, company):
        v = make_vehicle(company, current_odometer_km=1000)
        body = {"vehicle": v.pk, "reading_km": 900, "source": "correction", "note": "typo"}
        assert staff.post(self.URL, body, format="json").status_code == 403
        assert owner.post(self.URL, body, format="json").status_code == 201
        v.refresh_from_db()
        assert v.current_odometer_km == 900

    def test_automatic_sources_not_accepted(self, owner, company):
        v = make_vehicle(company)
        res = owner.post(self.URL, {"vehicle": v.pk, "reading_km": 5, "source": "trip_end"}, format="json")
        assert res.status_code == 400

    def test_readings_are_append_only(self, owner, company):
        v = make_vehicle(company)
        r = owner.post(self.URL, {"vehicle": v.pk, "reading_km": 10}, format="json").data
        assert owner.patch(f"{self.URL}{r['id']}/", {"reading_km": 1}, format="json").status_code == 405
        assert owner.delete(f"{self.URL}{r['id']}/").status_code == 405


# --- Services -------------------------------------------------------------------


class TestServices:
    URL = "/api/fleet/services/"

    def test_regular_service_sets_next_due_and_logs_odometer(self, staff, company):
        v = make_vehicle(company, current_odometer_km=10000, service_interval_km=5000, service_interval_days=180)
        res = staff.post(
            self.URL,
            {"vehicle": v.pk, "service_date": str(TODAY()), "odometer_km": 10200, "cost_cents": 1500000},
            format="json",
        )
        assert res.status_code == 201, res.data
        assert res.data["next_service_km"] == 15200
        assert res.data["next_service_date"] == str(TODAY() + timedelta(days=180))
        v.refresh_from_db()
        assert v.current_odometer_km == 10200
        assert OdometerReading.objects.filter(source="service", reading_km=10200).exists()

    def test_late_entered_service_does_not_lower_odometer(self, staff, company):
        v = make_vehicle(company, current_odometer_km=20000)
        res = staff.post(
            self.URL,
            {"vehicle": v.pk, "service_date": str(TODAY() - timedelta(days=60)), "odometer_km": 15000},
            format="json",
        )
        assert res.status_code == 201
        v.refresh_from_db()
        assert v.current_odometer_km == 20000

    def test_service_due_status(self, company):
        v = make_vehicle(company, current_odometer_km=0)
        assert v.service_due()["status"] == "unknown"
        ServiceRecord.objects.create(
            company=company, vehicle=v, service_date=TODAY(), odometer_km=0,
            next_service_km=5000, next_service_date=TODAY() + timedelta(days=180),
        )
        assert v.service_due()["status"] == "ok"
        v.current_odometer_km = 4600
        assert v.service_due()["status"] == "due_soon"
        v.current_odometer_km = 5000
        assert v.service_due()["status"] == "overdue"

    def test_next_km_must_be_ahead(self, staff, company):
        v = make_vehicle(company)
        res = staff.post(
            self.URL,
            {"vehicle": v.pk, "service_date": str(TODAY()), "odometer_km": 100, "next_service_km": 50},
            format="json",
        )
        assert res.status_code == 400


# --- Documents ------------------------------------------------------------------


class TestDocuments:
    URL = "/api/fleet/documents/"

    def test_expiring_types_need_expiry(self, staff, company):
        v = make_vehicle(company)
        res = staff.post(self.URL, {"vehicle": v.pk, "doc_type": "insurance"}, format="json")
        assert res.status_code == 400 and "expires_on" in res.data
        res = staff.post(self.URL, {"vehicle": v.pk, "doc_type": "registration"}, format="json")
        assert res.status_code == 201

    def test_database_also_requires_expiry(self, company):
        v = make_vehicle(company)
        with pytest.raises(IntegrityError):
            add_doc(v, "insurance", days=None)

    def test_status(self, company):
        v = make_vehicle(company)
        assert add_doc(v, days=100).status() == "valid"
        assert add_doc(v, days=20).status() == "expiring"
        assert add_doc(v, days=-1).status() == "expired"

    def test_compliance_uses_latest_document(self, company):
        v = make_vehicle(company)
        add_doc(v, "revenue_licence", days=100)
        add_doc(v, "insurance", days=-10)
        assert v.compliance_problems() == ["insurance:expired"]
        add_doc(v, "insurance", days=355)  # renewed
        assert v.compliance_problems() == []
        # A booking ending after the licence expires is a problem
        assert v.compliance_problems(until=TODAY() + timedelta(days=101)) == ["revenue_licence:expired"]

    def test_upload_and_private_download(self, staff, member_client, company, other_company):
        v = make_vehicle(company)
        res = staff.post(
            self.URL,
            {"vehicle": v.pk, "doc_type": "insurance", "expires_on": "2030-01-01", "file": pdf()},
            format="multipart",
        )
        assert res.status_code == 201, res.data
        assert "file" not in res.data  # raw storage path is never exposed
        url = res.data["file_url"]
        assert url.endswith(f"/api/fleet/documents/{res.data['id']}/file/")

        download = staff.get(url)
        assert download.status_code == 200
        assert b"".join(download.streaming_content).startswith(b"%PDF")

        outsider = member_client(other_company, "owner")
        assert outsider.get(url, HTTP_X_TENANT="xyz").status_code == 404

    def test_rejects_unsupported_file_type(self, staff, company):
        v = make_vehicle(company)
        bad = SimpleUploadedFile("x.exe", b"MZ", content_type="application/octet-stream")
        res = staff.post(
            self.URL,
            {"vehicle": v.pk, "doc_type": "other", "file": bad},
            format="multipart",
        )
        assert res.status_code == 400

    def test_filter_expiring_and_expired(self, staff, company):
        v = make_vehicle(company)
        add_doc(v, days=10)
        add_doc(v, "revenue_licence", days=-3)
        add_doc(v, "emission_test", days=300)
        assert staff.get(self.URL, {"status": "expiring"}).data["count"] == 1
        assert staff.get(self.URL, {"status": "expired"}).data["count"] == 1


# --- Partners -------------------------------------------------------------------


class TestPartnerAgreements:
    URL = "/api/fleet/agreements/"

    @pytest.fixture
    def partner(self, company):
        return PartnerOwner.objects.create(company=company, name="Sunil", phone="0711111111")

    def body(self, vehicle, partner, **kw):
        return {
            "vehicle": vehicle.pk,
            "owner": partner.pk,
            "payout_type": "percent",
            "owner_percent": "70.00",
            "start_date": "2026-01-01",
            **kw,
        }

    def test_create_and_shown_on_vehicle(self, owner, company, partner):
        v = make_vehicle(company, ownership="partner")
        res = owner.post(self.URL, self.body(v, partner), format="json")
        assert res.status_code == 201, res.data
        detail = owner.get(f"{V}{v.pk}/").data
        assert detail["current_agreement"]["owner_name"] == "Sunil"

    def test_only_partner_vehicles(self, owner, company, partner):
        v = make_vehicle(company)
        assert owner.post(self.URL, self.body(v, partner), format="json").status_code == 400

    def test_payout_validation(self, owner, company, partner):
        v = make_vehicle(company, ownership="partner")
        assert owner.post(self.URL, self.body(v, partner, owner_percent="150"), format="json").status_code == 400
        res = owner.post(
            self.URL, self.body(v, partner, payout_type="fixed_monthly", owner_percent=None), format="json"
        )
        assert res.status_code == 400 and "monthly_amount_cents" in res.data

    def test_overlap_rejected(self, owner, company, partner):
        v = make_vehicle(company, ownership="partner")
        owner.post(self.URL, self.body(v, partner, end_date="2026-06-30"), format="json")
        assert owner.post(self.URL, self.body(v, partner, start_date="2026-06-30"), format="json").status_code == 400
        assert owner.post(self.URL, self.body(v, partner, start_date="2026-07-01"), format="json").status_code == 201

    def test_overlap_blocked_by_database(self, company, partner):
        v = make_vehicle(company, ownership="partner")
        common = dict(company=company, vehicle=v, owner=partner, payout_type="percent", owner_percent=60)
        PartnerAgreement.objects.create(start_date="2026-01-01", **common)  # open-ended
        with pytest.raises(IntegrityError):
            PartnerAgreement.objects.create(start_date="2027-01-01", **common)

    def test_staff_cannot_set_money_terms(self, staff, company, partner):
        v = make_vehicle(company, ownership="partner")
        assert staff.post(self.URL, self.body(v, partner), format="json").status_code == 403
        assert staff.get(self.URL).status_code == 200

    def test_owner_with_agreements_cannot_be_deleted(self, owner, company, partner):
        v = make_vehicle(company, ownership="partner")
        owner.post(self.URL, self.body(v, partner), format="json")
        res = owner.delete(f"/api/fleet/partners/{partner.pk}/")
        assert res.status_code == 400


# --- Alerts ---------------------------------------------------------------------


class TestAlerts:
    @pytest.mark.parametrize(
        "days,bucket", [(45, None), (30, "30"), (20, "30"), (14, "14"), (8, "14"), (7, "7"), (1, "1"), (0, "1"), (-1, "expired")]
    )
    def test_buckets(self, days, bucket):
        assert document_bucket(days) == bucket

    def test_alerts_go_to_owners_and_managers_once(self, owner, staff, member_client, company):
        manager = member_client(company, "manager")
        v = make_vehicle(company)
        add_doc(v, "insurance", days=10)
        add_doc(v, "revenue_licence", days=-2)

        created = send_company_fleet_alerts(company)
        assert created == 4  # 2 documents x (owner + manager)
        assert Notification.objects.filter(recipient=staff.user).count() == 0
        assert Notification.objects.filter(recipient=manager.user).count() == 2
        assert len(mail.outbox) == 2  # only the owner has an email address
        assert send_company_fleet_alerts(company) == 0  # re-run: no duplicates

        expired = Notification.objects.get(recipient=owner.user, kind="document_expired")
        assert expired.level == "danger"
        assert "WP CAB-1234" in expired.title

    def test_next_bucket_alerts_again(self, owner, company):
        v = make_vehicle(company)
        doc = add_doc(v, days=20)
        assert send_company_fleet_alerts(company) == 1
        assert send_company_fleet_alerts(company, today=doc.expires_on - timedelta(days=7)) == 1
        assert send_company_fleet_alerts(company, today=doc.expires_on + timedelta(days=1)) == 1

    def test_renewed_document_stops_alerts(self, owner, company):
        v = make_vehicle(company)
        add_doc(v, days=5)
        add_doc(v, days=370)
        assert send_company_fleet_alerts(company) == 0

    def test_inactive_vehicles_ignored(self, owner, company):
        v = make_vehicle(company, status="inactive")
        add_doc(v, days=-5)
        assert send_company_fleet_alerts(company) == 0

    def test_service_overdue_alert(self, owner, company):
        v = make_vehicle(company, current_odometer_km=6000)
        ServiceRecord.objects.create(company=company, vehicle=v, service_date=TODAY(), odometer_km=0, next_service_km=5000)
        assert send_company_fleet_alerts(company) == 1
        assert Notification.objects.get().kind == "service_overdue"

    def test_alerts_in_sinhala_for_sinhala_users(self, owner, company):
        owner.user.preferred_language = "si"
        owner.user.save()
        v = make_vehicle(company)
        add_doc(v, days=-1)
        send_company_fleet_alerts(company)
        assert "කල් ඉකුත්" in Notification.objects.get().title

    def test_daily_task_runs_for_all_companies(self, owner, member_client, company, other_company):
        member_client(other_company, "owner")
        add_doc(make_vehicle(company), days=3)
        add_doc(make_vehicle(other_company), days=3)
        from apps.fleet.tasks import send_fleet_alerts

        assert send_fleet_alerts.delay().get() == 2


# --- Summary, notifications, public -------------------------------------------------


def test_fleet_summary(owner, company):
    v = make_vehicle(company)
    make_vehicle(company, "X-2", status="maintenance")
    add_doc(v, days=10)
    add_doc(v, "revenue_licence", days=-1)
    data = owner.get("/api/fleet/summary/").data
    assert data["vehicles"]["total"] == 2
    assert data["vehicles"]["by_status"]["maintenance"] == 1
    assert data["documents"]["expired"] == 1
    assert data["documents"]["expiring"] == 1
    assert data["documents"]["items"][0]["doc_type"] == "revenue_licence"  # most urgent first


def test_notifications_api(owner, member_client, company):
    manager = member_client(company, "manager")
    add_doc(make_vehicle(company), days=-1)
    send_company_fleet_alerts(company)
    res = owner.get("/api/notifications/")
    assert res.data["count"] == 1  # not the manager's copy
    nid = res.data["results"][0]["id"]
    assert owner.get("/api/notifications/unread_count/").data == {"count": 1}
    assert owner.post(f"/api/notifications/{nid}/read/").status_code == 200
    assert owner.get("/api/notifications/unread_count/").data == {"count": 0}
    assert manager.post(f"/api/notifications/{nid}/read/").status_code == 404


class TestPublicVehicles:
    URL = "/api/public/vehicles/"

    def test_lists_only_bookable_vehicles_without_internal_fields(self, api, company, other_company):
        make_vehicle(company, "A-1")
        make_vehicle(company, "A-2", status="maintenance")
        make_vehicle(company, "A-3", show_on_website=False)
        make_vehicle(other_company, "B-1")
        res = api.get(self.URL, HTTP_X_TENANT="abc")
        assert res.status_code == 200
        assert res.data["count"] == 1
        row = res.data["results"][0]
        assert "registration_no" not in row and "current_odometer_km" not in row
        assert row["daily_rate_cents"] == 800000

    def test_needs_company(self, api):
        assert api.get(self.URL).status_code == 404


class TestPartnerVehicleOnCreate:
    BODY = {"registration_no": "PV-1", "make": "Toyota", "model": "Prius", "ownership": "partner",
            "driver_option": "self_drive", "daily_rate_cents": 1_000_000}

    def owner_of(self, company):
        return PartnerOwner.objects.create(company=company, name="Sunil", phone="0711111111")

    def test_vehicle_and_agreement_created_together(self, owner, company):
        p = self.owner_of(company)
        terms = {"owner": p.pk, "payout_type": "fixed_per_hire", "hire_amount_cents": 500_000, "owner_percent": "50",
                 "start_date": str(timezone.localdate())}
        res = owner.post(V, {**self.BODY, "agreement": terms}, format="json")
        assert res.status_code == 201, res.data
        a = PartnerAgreement.objects.get(vehicle_id=res.data["id"])
        assert (a.owner, a.payout_type, a.hire_amount_cents, a.owner_percent) == (p, "fixed_per_hire", 500_000, None)

    def test_terms_must_match_the_portion_type(self, owner, company):
        p = self.owner_of(company)
        res = owner.post(V, {**self.BODY, "agreement": {"owner": p.pk, "payout_type": "percent", "start_date": "2026-01-01"}}, format="json")
        assert res.status_code == 400 and "owner_percent" in res.data["agreement"]
        assert not Vehicle.objects.exists()

    def test_only_for_partner_vehicles_and_this_companys_partners(self, owner, company, other_company):
        p = self.owner_of(company)
        terms = {"owner": p.pk, "payout_type": "percent", "owner_percent": "70", "start_date": "2026-01-01"}
        res = owner.post(V, {**self.BODY, "ownership": "owned", "agreement": terms}, format="json")
        assert res.status_code == 400 and "agreement" in res.data
        stranger = self.owner_of(other_company)
        res = owner.post(V, {**self.BODY, "agreement": {**terms, "owner": stranger.pk}}, format="json")
        assert res.status_code == 400 and "owner" in res.data["agreement"]

    def test_staff_cannot_set_terms(self, staff, company):
        p = self.owner_of(company)
        terms = {"owner": p.pk, "payout_type": "percent", "owner_percent": "70", "start_date": "2026-01-01"}
        res = staff.post(V, {**self.BODY, "agreement": terms}, format="json")
        assert res.status_code == 400 and "agreement" in res.data


def png(name="car.png"):
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (8, 6), "blue").save(buf, "PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def test_at_most_five_photos_per_vehicle(owner, company):
    v = make_vehicle(company)
    for i in range(5):
        res = owner.post(f"{V}{v.pk}/photos/", {"image": png(f"{i}.png")}, format="multipart")
        assert res.status_code == 201, res.data
    res = owner.post(f"{V}{v.pk}/photos/", {"image": png()}, format="multipart")
    assert res.status_code == 400 and "image" in res.data
    assert v.photos.count() == 5


class TestPublicAvailability:
    URL = "/api/public/vehicles/"

    def regs(self, api, **params):
        res = api.get(self.URL, params, HTTP_X_TENANT="abc")
        assert res.status_code == 200, res.data
        return sorted(r["model"] for r in res.data["results"])

    def test_filters_by_dates_papers_and_driver(self, api, company):
        from apps.bookings.models import Booking
        from apps.bookings.test_bookings import customer_client

        free = make_vehicle(company, "F-1", model="Free")
        busy = make_vehicle(company, "B-1", model="Busy", driver_option="required", daily_rate_with_driver_cents=1)
        lapsed = make_vehicle(company, "L-1", model="Lapsed", driver_option="self_drive")
        for v in (free, busy, lapsed):
            add_doc(v, "insurance", days=200)
            add_doc(v, "revenue_licence", days=200)
        lapsed.documents.filter(doc_type="insurance").update(expires_on=timezone.localdate() + timedelta(days=5))
        cust = customer_client(company, "+94771112222")
        start = timezone.now() + timedelta(days=3)
        Booking.objects.create(
            company=company, customer=cust.user.customer_profiles.get(company=company), vehicle=busy, start_at=start, end_at=start + timedelta(days=2),
            status="confirmed", blocks_vehicle=True, days=2, daily_rate_cents=1, rental_cents=2, total_cents=2, advance_due_cents=0,
        )
        assert self.regs(api) == ["Busy", "Free", "Lapsed"]
        window = {"start": (start + timedelta(hours=1)).isoformat(), "end": (start + timedelta(days=10)).isoformat()}
        assert self.regs(api, **window) == ["Free"]  # Busy is booked, Lapsed's insurance runs out
        later = {"start": (start + timedelta(days=3)).isoformat(), "end": (start + timedelta(days=4)).isoformat()}
        assert self.regs(api, **later) == ["Busy", "Free"]  # after Busy's booking; Lapsed still lapses
        soon = {"start": (timezone.now() + timedelta(days=1)).isoformat(), "end": (timezone.now() + timedelta(days=2)).isoformat()}
        assert self.regs(api, **soon) == ["Busy", "Free", "Lapsed"]
        assert self.regs(api, driver="1") == ["Busy", "Free"]
        assert self.regs(api, driver="0") == ["Free", "Lapsed"]

    def test_bad_dates(self, api, company):
        assert api.get(self.URL, {"start": "x", "end": "y"}, HTTP_X_TENANT="abc").status_code == 400
        now = timezone.now().isoformat()
        assert api.get(self.URL, {"start": now, "end": now}, HTTP_X_TENANT="abc").status_code == 400
