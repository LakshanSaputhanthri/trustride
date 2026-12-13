import logging

from celery import shared_task

from apps.companies.models import Company

from . import services

logger = logging.getLogger("apps.bookings")


@shared_task
def release_expired_holds():
    return services.release_expired_holds()


@shared_task
def expire_old_drafts():
    total = 0
    for company in Company.objects.all():
        try:
            total += services.expire_old_drafts(company)
        except Exception:
            logger.exception("Expiring drafts failed for company %s", company.pk)
    return total
