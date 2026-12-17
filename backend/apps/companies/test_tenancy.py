import pytest
from django.core.exceptions import ValidationError
from django.test import RequestFactory

from apps.accounts.models import Membership, User
from apps.accounts.permissions import ADMIN_ROLES, IsCompanyMember, has_company_role
from apps.companies.middleware import TenantMiddleware
from apps.companies.models import Company

pytestmark = pytest.mark.django_db


def resolve(host="api.trustride.lk", header=None):
    rf = RequestFactory()
    extra = {"HTTP_X_TENANT": header} if header is not None else {}
    req = rf.get("/", HTTP_HOST=host, **extra)
    TenantMiddleware(lambda r: r)(req)
    return req.company


class TestTenantResolution:
    @pytest.fixture(autouse=True)
    def _domain(self, settings):
        settings.TENANT_ROOT_DOMAIN = "trustride.lk"
        settings.ALLOWED_HOSTS = [".trustride.lk"]

    def test_from_header(self, company):
        assert resolve(header="abc") == company

    def test_from_subdomain(self, company):
        assert resolve(host="abc.trustride.lk") == company

    def test_header_beats_subdomain(self, company, other_company):
        assert resolve(host="abc.trustride.lk", header="xyz") == other_company

    def test_reserved_subdomain_is_not_a_company(self, company):
        assert resolve(host="admin.trustride.lk") is None

    def test_unknown_company(self):
        assert resolve(header="nope") is None

    def test_suspended_company_not_resolved(self, company):
        company.status = Company.Status.SUSPENDED
        company.save()
        assert resolve(header="abc") is None


class TestCompanySlug:
    @pytest.mark.parametrize("slug", ["admin", "api", "-abc", "ab", "ABC", "a_b"])
    def test_invalid_slugs(self, slug):
        with pytest.raises(ValidationError):
            Company(name="X", slug=slug).full_clean()

    def test_valid_slug(self):
        Company(name="X", slug="lanka-cabs-2").full_clean()


class TestPublicCompanyEndpoint:
    def test_returns_current_company(self, api, company):
        res = api.get("/api/public/company/", HTTP_X_TENANT="abc")
        assert res.status_code == 200
        assert res.data["name"] == "ABC Rentals"

    def test_404_without_company(self, api):
        res = api.get("/api/public/company/")
        assert res.status_code == 404 and "suspended" not in res.data

    def test_suspended_company_is_flagged(self, api, company):
        company.status = company.Status.SUSPENDED
        company.save()
        res = api.get("/api/public/company/", HTTP_X_TENANT="abc")
        assert res.status_code == 404 and res.data["suspended"] is True
        assert "name" not in res.data


class TestCompanyPermissions:
    def _req(self, user, company):
        req = RequestFactory().get("/")
        req.user = user
        req.company = company
        return req

    def test_member_allowed_only_in_own_company(self, company, other_company):
        user = User.objects.create_user("0771234567")
        Membership.objects.create(company=company, user=user, role=Membership.Role.STAFF)
        perm = IsCompanyMember()
        assert perm.has_permission(self._req(user, company), None)
        assert not perm.has_permission(self._req(user, other_company), None)

    def test_role_restriction(self, company):
        user = User.objects.create_user("0771234567")
        Membership.objects.create(company=company, user=user, role=Membership.Role.DRIVER)
        assert not has_company_role(*ADMIN_ROLES)().has_permission(self._req(user, company), None)

    def test_inactive_membership_denied(self, company):
        user = User.objects.create_user("0771234567")
        Membership.objects.create(company=company, user=user, role=Membership.Role.OWNER, is_active=False)
        assert not IsCompanyMember().has_permission(self._req(user, company), None)
