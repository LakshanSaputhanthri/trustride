import re

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.companies.models import Company


@pytest.fixture(autouse=True)
def _test_settings(settings):
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.SMS_BACKEND = "console"
    from config.celery import app

    app.conf.task_always_eager = True
    cache.clear()  # reset DRF throttle counters


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def company(db):
    return Company.objects.create(name="ABC Rentals", slug="abc", status=Company.Status.ACTIVE)


@pytest.fixture
def other_company(db):
    return Company.objects.create(name="XYZ Cabs", slug="xyz", status=Company.Status.ACTIVE)


@pytest.fixture
def sent_sms(monkeypatch):
    """Capture SMS messages instead of sending them; returns a list of (phone, message)."""
    outbox = []
    monkeypatch.setattr("apps.accounts.tasks.send_sms", lambda p, m: outbox.append((p, m)))
    return outbox


def last_code(outbox):
    return re.search(r"\b(\d{6})\b", outbox[-1][1]).group(1)


@pytest.fixture(autouse=True)
def _media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def member_client(db):
    """member_client(company, role, phone=None) -> APIClient logged in, X-Tenant set."""
    from rest_framework_simplejwt.tokens import RefreshToken

    from apps.accounts.models import Membership, User

    counter = iter(range(1000))

    def make(company, role=Membership.Role.OWNER, phone=None, email=""):
        phone = phone or f"+9477{next(counter):07d}"
        user = User.objects.create_user(phone, email=email)
        Membership.objects.create(company=company, user=user, role=role)
        client = APIClient()
        token = RefreshToken.for_user(user).access_token
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_TENANT=company.slug)
        client.user = user
        return client

    return make


@pytest.fixture
def owner(company, member_client):
    return member_client(company, "owner", email="owner@abc.lk")


@pytest.fixture
def staff(company, member_client):
    return member_client(company, "staff")
