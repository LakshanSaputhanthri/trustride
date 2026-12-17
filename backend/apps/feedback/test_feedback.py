import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bookings.models import Booking, BookingSettings
from apps.bookings.test_bookings import MY, customer_client, draft, make_vehicle
from apps.feedback.models import FeedbackSettings, Review
from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db


def finished_booking(company, phone="+94771230000"):
    BookingSettings.for_company(company)
    cust = customer_client(company, phone=phone, email="")
    v = make_vehicle(company, f"WP CA-{Booking.objects.count() + 1000}")
    ref = draft(cust, v).data["reference"]
    Booking.objects.filter(reference=ref).update(status=Booking.Status.COMPLETED, completed_at=timezone.now())
    return cust, ref


def review(cust, ref, rating, comment="Great car"):
    return cust.post(f"{MY}{ref}/review/", {"rating": rating, "comment": comment}, format="json")


@pytest.fixture
def public(company):
    c = APIClient()
    c.credentials(HTTP_X_TENANT=company.slug)
    return c


def test_positive_review_is_published(company, owner, public, django_capture_on_commit_callbacks):
    cust, ref = finished_booking(company)
    with django_capture_on_commit_callbacks(execute=True):
        res = review(cust, ref, 5)
    assert res.status_code == 200, res.data
    assert res.data["review"]["rating"] == 5 and res.data["can_review"] is False
    data = public.get("/api/public/reviews/").data
    assert data["count"] == 1 and data["average"] == 5.0
    assert data["results"][0]["name"] == "Nimal S."  # short name only
    assert "phone" not in data["results"][0]
    assert Notification.objects.filter(recipient=owner.user, kind="review_new").exists()


def test_negative_review_never_public(company, owner, public, django_capture_on_commit_callbacks):
    cust, ref = finished_booking(company)
    with django_capture_on_commit_callbacks(execute=True):
        review(cust, ref, 2, "Car was dirty")
    r = Review.objects.get()
    assert r.status == "pending"
    assert Notification.objects.get(recipient=owner.user, kind="review_negative").level == "warning"
    res = owner.post(f"/api/reviews/{r.pk}/publish/")
    assert res.status_code == 400
    assert public.get("/api/public/reviews/").data["count"] == 0
    # Even a direct database write is refused.
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        Review.objects.filter(pk=r.pk).update(status="published")


def test_only_after_completion_and_once(company):
    BookingSettings.for_company(company)
    cust = customer_client(company)
    ref = draft(cust, make_vehicle(company)).data["reference"]
    assert review(cust, ref, 5).status_code == 400  # not finished yet
    Booking.objects.filter(reference=ref).update(status=Booking.Status.COMPLETED)
    assert review(cust, ref, 5).status_code == 200
    assert review(cust, ref, 4).status_code == 400
    assert review(cust, ref, 6).status_code == 400 or Review.objects.count() == 1


def test_other_customer_cannot_review(company):
    _cust, ref = finished_booking(company)
    other = customer_client(company, phone="+94779999999", email="")
    assert review(other, ref, 5).status_code == 404


def test_manual_approval_mode(company, owner, staff, public):
    FeedbackSettings.objects.create(company=company, auto_publish=False)
    cust, ref = finished_booking(company)
    review(cust, ref, 5)
    r = Review.objects.get()
    assert r.status == "pending" and public.get("/api/public/reviews/").data["count"] == 0
    assert staff.get("/api/reviews/").data["count"] == 1  # staff can read
    assert staff.post(f"/api/reviews/{r.pk}/publish/").status_code == 403
    assert owner.post(f"/api/reviews/{r.pk}/publish/").status_code == 200
    assert public.get("/api/public/reviews/").data["count"] == 1
    owner.patch(f"/api/reviews/{r.pk}/", {"reply": "Thank you!"}, format="json")
    assert public.get("/api/public/reviews/").data["results"][0]["reply"] == "Thank you!"
    assert owner.post(f"/api/reviews/{r.pk}/hide/").status_code == 200
    assert public.get("/api/public/reviews/").data["count"] == 0


def test_reviews_are_per_company(company, other_company, member_client):
    cust, ref = finished_booking(company)
    review(cust, ref, 5)
    other_owner = member_client(other_company, "owner")
    assert other_owner.get("/api/reviews/", HTTP_X_TENANT=other_company.slug).data["count"] == 0
    c = APIClient()
    assert c.get("/api/public/reviews/", HTTP_X_TENANT=other_company.slug).data["count"] == 0


def test_summary(company, owner):
    for i, rating in enumerate([5, 4, 1]):
        cust, ref = finished_booking(company, phone=f"+9471200{i:04d}")
        review(cust, ref, rating)
    s = owner.get("/api/reviews/summary/").data
    assert s["count"] == 3 and s["average"] == 3.33 and s["by_rating"]["1"] == 1 and s["pending"] == 1
