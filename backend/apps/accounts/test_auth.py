from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import Customer, Membership, PhoneOTP, User
from conftest import last_code

pytestmark = pytest.mark.django_db

REQ = "/api/auth/otp/request/"
VERIFY = "/api/auth/otp/verify/"


def request_code(api, phone="0771234567", tenant="abc"):
    return api.post(REQ, {"phone": phone}, HTTP_X_TENANT=tenant, format="json")


def verify(api, code, phone="0771234567", tenant="abc", portal="site"):
    return api.post(
        VERIFY, {"phone": phone, "code": code, "portal": portal}, HTTP_X_TENANT=tenant, format="json"
    )


class TestPhoneNormalisation:
    def test_local_format_stored_as_e164(self):
        user = User.objects.create_user("077 123 4567")
        assert user.phone == "+94771234567"

    def test_invalid_phone_rejected(self, api, company, sent_sms):
        res = request_code(api, phone="12345")
        assert res.status_code == 400
        assert sent_sms == []


class TestCustomerOTPLogin:
    def test_first_login_creates_user_and_customer(self, api, company, sent_sms):
        assert request_code(api).status_code == 200
        assert sent_sms[0][0] == "+94771234567"
        assert "ABC Rentals" in sent_sms[0][1]

        res = verify(api, last_code(sent_sms))
        assert res.status_code == 200, res.data
        assert res.data["access"] and res.data["refresh"]
        user = User.objects.get(phone="+94771234567")
        assert not user.has_usable_password()
        assert Customer.objects.filter(company=company, user=user).exists()

    def test_same_phone_gets_separate_customer_per_company(self, api, company, other_company, sent_sms):
        request_code(api, tenant="abc")
        verify(api, last_code(sent_sms), tenant="abc")
        PhoneOTP.objects.update(created_at=timezone.now() - timedelta(minutes=5))  # skip cooldown
        request_code(api, tenant="xyz")
        verify(api, last_code(sent_sms), tenant="xyz")
        assert User.objects.count() == 1
        assert Customer.objects.count() == 2

    def test_wrong_code_rejected(self, api, company, sent_sms):
        request_code(api)
        res = verify(api, "000000" if last_code(sent_sms) != "000000" else "111111")
        assert res.status_code == 400
        assert not User.objects.exists()

    def test_code_cannot_be_reused(self, api, company, sent_sms):
        request_code(api)
        code = last_code(sent_sms)
        assert verify(api, code).status_code == 200
        assert verify(api, code).status_code == 400

    def test_locked_after_max_attempts(self, api, company, sent_sms, settings):
        request_code(api)
        code = last_code(sent_sms)
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(settings.OTP_MAX_ATTEMPTS):
            verify(api, wrong)
        assert verify(api, code).status_code == 400  # correct code no longer works

    def test_expired_code_rejected(self, api, company, sent_sms):
        request_code(api)
        PhoneOTP.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        assert verify(api, last_code(sent_sms)).status_code == 400

    def test_resend_cooldown(self, api, company, sent_sms):
        request_code(api)
        res = request_code(api)
        assert res.status_code == 429
        assert res.data["resend_in"] > 0
        assert len(sent_sms) == 1

    def test_new_code_invalidates_old(self, api, company, sent_sms):
        request_code(api)
        old = last_code(sent_sms)
        PhoneOTP.objects.update(created_at=timezone.now() - timedelta(minutes=5))
        request_code(api)
        new = last_code(sent_sms)
        if old != new:
            assert verify(api, old).status_code == 400
        assert verify(api, new).status_code == 200

    def test_daily_cap(self, api, company, sent_sms, settings):
        settings.OTP_MAX_PER_PHONE_PER_DAY = 2
        for _ in range(2):
            request_code(api)
            PhoneOTP.objects.update(created_at=timezone.now() - timedelta(minutes=5))
        assert request_code(api).status_code == 429

    def test_site_login_needs_company(self, api, sent_sms):
        request_code(api, tenant="")
        assert verify(api, last_code(sent_sms), tenant="nope").status_code == 404

    def test_blocked_customer_cannot_log_in(self, api, company, sent_sms):
        user = User.objects.create_user("0771234567")
        Customer.objects.create(company=company, user=user, is_blocked=True)
        request_code(api)
        assert verify(api, last_code(sent_sms)).status_code == 403


LOGIN = "/api/auth/login/"
PASSWORD = "/api/auth/password/"


def staff_user(company, role=Membership.Role.OWNER, email="nimal@example.com", password="S3cure-pass-123"):
    user = User.objects.create_user("0771234567", password=password, email=email, full_name="Nimal")
    Membership.objects.create(company=company, user=user, role=role)
    return user


class TestStaffLogin:
    def test_staff_otp_is_refused(self, api, company, sent_sms):
        staff_user(company)
        request_code(api, tenant="")
        res = verify(api, last_code(sent_sms), tenant="", portal="staff")
        assert res.status_code == 400
        assert "access" not in res.data

    def test_email_login_lists_memberships(self, api, company):
        staff_user(company, role=Membership.Role.DRIVER)
        res = api.post(LOGIN, {"email": " Nimal@Example.com ", "password": "S3cure-pass-123"}, format="json")
        assert res.status_code == 200
        assert "access" in res.data and "refresh" in res.data
        assert res.data["user"]["memberships"] == [
            {"company_slug": "abc", "company_name": "ABC Rentals", "role": "driver", "suspended": False}
        ]

    def test_wrong_password_and_unknown_email_look_the_same(self, api, company):
        staff_user(company)
        wrong = api.post(LOGIN, {"email": "nimal@example.com", "password": "nope"}, format="json")
        unknown = api.post(LOGIN, {"email": "who@example.com", "password": "nope"}, format="json")
        assert wrong.status_code == unknown.status_code == 400
        assert wrong.data == unknown.data

    def test_user_without_company_cannot_log_in(self, api, company):
        User.objects.create_user("0771234567", password="S3cure-pass-123", email="nimal@example.com")
        res = api.post(LOGIN, {"email": "nimal@example.com", "password": "S3cure-pass-123"}, format="json")
        assert res.status_code == 403

    def test_inactive_membership_or_user_cannot_log_in(self, api, company):
        user = staff_user(company)
        Membership.objects.filter(user=user).update(is_active=False)
        creds = {"email": "nimal@example.com", "password": "S3cure-pass-123"}
        assert api.post(LOGIN, creds, format="json").status_code == 403
        Membership.objects.filter(user=user).update(is_active=True)
        User.objects.filter(pk=user.pk).update(is_active=False)
        assert api.post(LOGIN, creds, format="json").status_code == 400

    def test_otp_only_account_cannot_log_in_with_password(self, api, company):
        user = User.objects.create_user("0771234567", email="nimal@example.com")  # no password
        Membership.objects.create(company=company, user=user, role=Membership.Role.STAFF)
        res = api.post(LOGIN, {"email": "nimal@example.com", "password": ""}, format="json")
        assert res.status_code == 400

    def test_change_password(self, api, company):
        user = staff_user(company)
        api.force_authenticate(user)
        bad = api.post(PASSWORD, {"current_password": "wrong", "new_password": "An0ther-pass-456"}, format="json")
        assert bad.status_code == 400 and "current_password" in bad.data
        weak = api.post(PASSWORD, {"current_password": "S3cure-pass-123", "new_password": "123"}, format="json")
        assert weak.status_code == 400 and "new_password" in weak.data
        ok = api.post(PASSWORD, {"current_password": "S3cure-pass-123", "new_password": "An0ther-pass-456"}, format="json")
        assert ok.status_code == 204
        user.refresh_from_db()
        assert user.check_password("An0ther-pass-456")

    def test_change_password_needs_login(self, api):
        res = api.post(PASSWORD, {"current_password": "a", "new_password": "b"}, format="json")
        assert res.status_code == 401


class TestUserEmail:
    def test_email_is_stored_lowercase(self):
        assert User.objects.create_user("0771234567", email=" Nimal@Example.COM ").email == "nimal@example.com"

    def test_email_is_unique_ignoring_case(self):
        from django.db import IntegrityError

        User.objects.create_user("0771234567", email="nimal@example.com")
        User.objects.create_user("0771234568")  # many accounts without email are fine
        User.objects.create_user("0771234569")
        with pytest.raises(IntegrityError):
            User.objects.create_user("0771234560", email="NIMAL@example.com")

    def test_me_refuses_an_email_in_use(self, api, company):
        User.objects.create_user("0771234567", email="nimal@example.com")
        other = User.objects.create_user("0771234568")
        api.force_authenticate(other)
        res = api.patch("/api/auth/me/", {"email": "Nimal@example.com"}, format="json")
        assert res.status_code == 400 and "email" in res.data


class TestMe:
    def test_me_includes_customer_profile_for_current_company(self, api, company, sent_sms):
        request_code(api)
        token = verify(api, last_code(sent_sms)).data["access"]
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        res = api.get("/api/auth/me/", HTTP_X_TENANT="abc")
        assert res.status_code == 200
        assert res.data["phone"] == "+94771234567"
        assert res.data["customer"] is not None

    def test_me_requires_auth(self, api):
        assert api.get("/api/auth/me/").status_code == 401


class TestSinhala:
    def test_sms_and_errors_in_sinhala(self, api, company, sent_sms):
        res = api.post(REQ, {"phone": "0771234567"}, HTTP_X_TENANT="abc", HTTP_ACCEPT_LANGUAGE="si", format="json")
        assert res.data["detail"] == "කේතය යවන ලදී."
        assert "පිවිසුම් කේතය" in sent_sms[0][1]

    def test_new_customer_gets_request_language(self, api, company, sent_sms):
        api.post(REQ, {"phone": "0771234567"}, HTTP_X_TENANT="abc", format="json")
        api.post(
            VERIFY,
            {"phone": "0771234567", "code": last_code(sent_sms)},
            HTTP_X_TENANT="abc",
            HTTP_ACCEPT_LANGUAGE="si",
            format="json",
        )
        assert User.objects.get().preferred_language == "si"


def test_fixed_dev_code(settings):
    from apps.accounts.models import PhoneOTP

    settings.OTP_FIXED_CODE = "000000"
    otp, code = PhoneOTP.issue("+94771234567")
    assert code == "000000" and otp.check_code("000000")
    settings.OTP_FIXED_CODE = ""
    _otp, code = PhoneOTP.issue("+94771234567")
    assert len(code) == 6


def test_admin_login_accepts_local_phone(client, db):
    User.objects.create_superuser("0770000000", password="S3cure-pass-123")
    res = client.post("/super/login/?next=/super/", {"username": "0770000000", "password": "S3cure-pass-123"})
    assert res.status_code == 302 and res.url == "/super/"
    client.logout()
    res = client.post("/super/login/", {"username": "+94770000000", "password": "S3cure-pass-123"})
    assert res.status_code == 302
    res = client.post("/super/login/", {"username": "0770000000", "password": "wrong"})
    assert res.status_code == 200  # form shown again with the error


class TestDevSuperadmin:
    def _command(self, settings, debug=True, password="userpassword"):
        from django.core.management import call_command

        settings.DEBUG = debug
        settings.DEV_SUPERADMIN_PASSWORD = password
        settings.DEV_SUPERADMIN_LOGIN = "superadmin" if debug else ""
        call_command("create_dev_superadmin")

    def test_creates_superadmin_once(self, settings):
        self._command(settings)
        self._command(settings)
        user = User.objects.get(phone=settings.DEV_SUPERADMIN_PHONE)
        assert user.is_superuser and user.is_staff and user.check_password("userpassword")

    def test_skipped_without_debug(self, settings):
        self._command(settings, debug=False)
        assert not User.objects.filter(phone=settings.DEV_SUPERADMIN_PHONE).exists()

    def test_login_with_superadmin_name(self, settings):
        from django.contrib.auth import authenticate

        self._command(settings)
        assert authenticate(username="superadmin", password="userpassword") is not None
        assert authenticate(username="superadmin", password="wrong") is None

    def test_superadmin_name_ignored_without_debug(self, settings):
        from django.contrib.auth import authenticate

        self._command(settings)
        settings.DEBUG = False
        settings.DEV_SUPERADMIN_LOGIN = ""
        assert authenticate(username="superadmin", password="userpassword") is None
        assert authenticate(username=settings.DEV_SUPERADMIN_PHONE, password="userpassword") is not None


def test_admin_dashboard_renders_for_superadmin(settings, client):
    """The admin's language switcher needs language info for Sinhala."""
    User.objects.create_superuser("0770000000", "pw")
    client.login(username="0770000000", password="pw")
    res = client.get("/super/")
    assert res.status_code == 200
    assert b"System status" in res.content and b"Overdue invoices" in res.content


def test_platform_admin_creates_staff_user_with_email_and_password(client):
    admin_user = User.objects.create_superuser("0770000000", "pw")
    client.force_login(admin_user)
    res = client.post(
        "/super/accounts/user/add/",
        {
            "phone": "0771234567",
            "full_name": "Nimal",
            "email": "Nimal@Example.com",
            "password1": "S3cure-pass-123",
            "password2": "S3cure-pass-123",
            "usable_password": "true",
        },
    )
    assert res.status_code == 302, res.content.decode()[:2000]
    user = User.objects.get(phone="+94771234567")
    assert user.email == "nimal@example.com" and user.check_password("S3cure-pass-123")


class TestCustomerAccounts:
    SIGNUP, LOGIN = "/api/auth/signup/", "/api/auth/site-login/"
    PW = "Rental-pass-2027"

    def signup(self, api, outbox, phone="0779876543", email="kamal@example.com", code=None, **kw):
        if code is None:
            request_code(api, phone)
            code = last_code(outbox)
        body = {"full_name": "Kamal Perera", "email": email, "phone": phone, "code": code, "password": self.PW, **kw}
        return api.post(self.SIGNUP, body, format="json", HTTP_X_TENANT="abc")

    def test_signup_logs_in_and_creates_customer(self, api, company, sent_sms):
        res = self.signup(api, sent_sms)
        assert res.status_code == 201, res.data
        assert res.data["access"] and res.data["customer"]["full_name"] == "Kamal Perera"
        u = User.objects.get(phone="+94779876543")
        assert u.email == "kamal@example.com" and u.check_password(self.PW)
        assert Customer.objects.filter(company=company, user=u).exists()

    def test_signup_needs_the_sms_code(self, api, company, sent_sms):
        request_code(api, "0779876543")
        wrong = "111111" if last_code(sent_sms) != "111111" else "222222"
        res = self.signup(api, sent_sms, code=wrong)
        assert res.status_code == 400 and "code" in res.data
        assert not User.objects.filter(phone="+94779876543").exists()

    def test_signup_rejects_taken_email_weak_password_and_registered_phone(self, api, company, sent_sms):
        User.objects.create_user("0771111111", password="x", email="taken@example.com")
        assert "email" in self.signup(api, sent_sms, email="Taken@Example.com").data
        assert "password" in self.signup(api, sent_sms, password="123").data
        res = self.signup(api, sent_sms, phone="0771111111", email="new@example.com")
        assert res.status_code == 400 and "phone" in res.data

    def test_signup_takes_over_a_passwordless_office_customer(self, api, company, sent_sms):
        u = User.objects.create_user("0779876543")  # added by the office, never logged in
        Customer.objects.create(company=company, user=u, full_name="K. Perera")
        assert self.signup(api, sent_sms).status_code == 201
        u.refresh_from_db()
        assert u.email == "kamal@example.com" and u.has_usable_password()
        assert Customer.objects.get(company=company, user=u).full_name == "K. Perera"  # kept

    def test_login_with_email_and_password(self, api, company, sent_sms):
        self.signup(api, sent_sms)
        api.credentials()
        bad = api.post(self.LOGIN, {"email": "kamal@example.com", "password": "nope"}, format="json", HTTP_X_TENANT="abc")
        assert bad.status_code == 400
        res = api.post(self.LOGIN, {"email": "KAMAL@example.com", "password": self.PW}, format="json", HTTP_X_TENANT="abc")
        assert res.status_code == 200 and res.data["access"]

    def test_staff_account_can_book_as_customer_and_blocked_cannot_log_in(self, api, company):
        staff_user(company)
        res = api.post(self.LOGIN, {"email": "nimal@example.com", "password": "S3cure-pass-123"}, format="json", HTTP_X_TENANT="abc")
        assert res.status_code == 200
        Customer.objects.filter(company=company).update(is_blocked=True)
        res = api.post(self.LOGIN, {"email": "nimal@example.com", "password": "S3cure-pass-123"}, format="json", HTTP_X_TENANT="abc")
        assert res.status_code == 403

    def test_password_reset_by_email(self, api, company, mailoutbox):
        import re

        staff_user(company)
        res = api.post("/api/auth/password-reset/", {"email": "nimal@example.com"}, format="json", HTTP_X_TENANT="abc")
        assert res.status_code == 204 and len(mailoutbox) == 1
        assert api.post("/api/auth/password-reset/", {"email": "nobody@example.com"}, format="json", HTTP_X_TENANT="abc").status_code == 204
        assert len(mailoutbox) == 1  # nothing sent, same answer
        m = re.search(r"/reset-password\?uid=([\w-]+)&token=([\w-]+)", mailoutbox[0].body)
        assert m and "abc.localhost" in mailoutbox[0].body
        confirm = "/api/auth/password-reset/confirm/"
        bad = api.post(confirm, {"uid": m[1], "token": "x-y", "new_password": "Brand-new-pass-9"}, format="json")
        assert bad.status_code == 400
        ok = api.post(confirm, {"uid": m[1], "token": m[2], "new_password": "Brand-new-pass-9"}, format="json")
        assert ok.status_code == 204
        assert User.objects.get(email="nimal@example.com").check_password("Brand-new-pass-9")
        again = api.post(confirm, {"uid": m[1], "token": m[2], "new_password": "Other-pass-123"}, format="json")
        assert again.status_code == 400  # link works once
