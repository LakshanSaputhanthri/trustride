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
