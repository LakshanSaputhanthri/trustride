"""Customer reviews of completed bookings. Only positive reviews (4-5 stars) can be
shown on the company website; the company decides which ones."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.core.models import TenantScopedModel

POSITIVE = 4  # lowest rating that may be shown publicly


class Review(TenantScopedModel):
    class Status(models.TextChoices):
        PENDING = "pending", _("Waiting for review")
        PUBLISHED = "published", _("Shown on website")
        HIDDEN = "hidden", _("Not shown")

    booking = models.OneToOneField("bookings.Booking", on_delete=models.CASCADE, related_name="review")
    customer = models.ForeignKey("accounts.Customer", on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True, max_length=1000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reply = models.TextField(_("Company reply"), blank=True, max_length=1000)
    display_name = models.CharField(max_length=60, blank=True, help_text=_("Name shown on the website"))

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name="review_rating_1_5"),
            # The database itself refuses to publish a negative review.
            models.CheckConstraint(
                condition=~Q(status="published") | Q(rating__gte=POSITIVE), name="review_publish_positive_only"
            ),
        ]

    @property
    def is_positive(self) -> bool:
        return self.rating >= POSITIVE


class FeedbackSettings(TenantScopedModel):
    company = models.OneToOneField("companies.Company", on_delete=models.CASCADE, related_name="feedback_settings")
    auto_publish = models.BooleanField(
        _("Show 4-5 star reviews automatically"), default=True,
        help_text=_("When off, every review waits for you to approve it."),
    )

    @classmethod
    def for_company(cls, company):
        obj, _created = cls.objects.get_or_create(company=company)
        return obj
