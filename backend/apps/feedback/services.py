from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

from apps.bookings.models import Booking
from apps.notifications.models import Notification
from apps.notifications.services import company_admins, notify

from .models import FeedbackSettings, Review


def short_name(full_name: str) -> str:
    """'Nimal Perera' -> 'Nimal P.' for the website."""
    parts = full_name.split()
    if not parts:
        return ""
    return parts[0] if len(parts) == 1 else f"{parts[0]} {parts[-1][0]}."


def submit_review(booking: Booking, *, rating: int, comment: str) -> Review:
    if booking.status != Booking.Status.COMPLETED:
        raise ValidationError({"rating": _("You can review a booking after the trip is complete.")})
    auto = FeedbackSettings.for_company(booking.company).auto_publish
    customer = booking.customer
    review = Review(
        company=booking.company,
        booking=booking,
        customer=customer,
        rating=rating,
        comment=comment.strip(),
        display_name=short_name(customer.full_name or customer.user.full_name),
    )
    review.status = Review.Status.PUBLISHED if auto and review.is_positive else Review.Status.PENDING
    try:
        with transaction.atomic():
            review.save()
    except IntegrityError as exc:
        raise ValidationError({"rating": _("You have already reviewed this booking.")}) from exc

    ref = booking.reference
    if rating <= 2:
        level, kind = Notification.Level.WARNING, "review_negative"
    else:
        level, kind = Notification.Level.INFO, "review_new"

    def send():
        notify(
            booking.company,
            company_admins(booking.company),
            kind=kind,
            level=level,
            render=lambda: (
                _("New review (%(stars)s★) for %(ref)s") % {"stars": rating, "ref": ref},
                review.comment[:200],
            ),
            link="/reviews",
            data={"review_id": review.pk},
            email=rating <= 2,
        )

    transaction.on_commit(send)
    return review


def set_status(review: Review, status: str) -> Review:
    if status == Review.Status.PUBLISHED and not review.is_positive:
        raise ValidationError({"status": _("Only 4 and 5 star reviews can be shown on the website.")})
    review.status = status
    review.save(update_fields=["status", "updated_at"])
    return review
