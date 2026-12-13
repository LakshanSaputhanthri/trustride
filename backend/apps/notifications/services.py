import logging
from collections.abc import Callable

from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import translation

from apps.accounts.models import Membership, User

from .models import Notification

logger = logging.getLogger("apps.notifications")


def company_admins(company):
    """Active owners and managers of a company: they receive operational alerts."""
    return User.objects.filter(
        is_active=True,
        memberships__company=company,
        memberships__is_active=True,
        memberships__role__in=[Membership.Role.OWNER, Membership.Role.MANAGER],
    ).distinct()


def notify(
    company,
    recipients,
    *,
    kind: str,
    render: Callable[[], tuple[str, str]],
    level: str = Notification.Level.INFO,
    link: str = "",
    data: dict | None = None,
    dedupe_key: str = "",
    email: bool = True,
) -> list[Notification]:
    """Create one notification per recipient, in each recipient's language.

    `render` returns (title, body) and is called inside the recipient's language, so it
    should use gettext. Recipients that already have `dedupe_key` are skipped.
    Returns the notifications actually created.
    """
    created = []
    for user in recipients:
        if dedupe_key and Notification.objects.filter(
            company=company, recipient=user, dedupe_key=dedupe_key
        ).exists():
            continue
        with translation.override(user.preferred_language):
            title, body = render()
        try:
            with transaction.atomic():
                n = Notification.objects.create(
                    company=company,
                    recipient=user,
                    kind=kind,
                    level=level,
                    title=title,
                    body=body,
                    link=link,
                    data=data or {},
                    dedupe_key=dedupe_key,
                )
        except IntegrityError:
            continue  # created concurrently by another run
        created.append(n)
        if email and user.email:
            try:
                send_mail(f"[{company.name}] {title}", body, None, [user.email])
            except Exception:  # an email failure must not stop the other alerts
                logger.exception("Failed to email notification %s to user %s", n.pk, user.pk)
    return created
