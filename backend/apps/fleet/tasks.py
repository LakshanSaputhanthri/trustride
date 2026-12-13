import logging

from celery import shared_task

from apps.companies.models import Company

from .services import send_company_fleet_alerts

logger = logging.getLogger("apps.fleet")


@shared_task
def send_fleet_alerts():
    """Daily: document expiry and service-due alerts for every operational company."""
    total = 0
    for company in Company.objects.exclude(status=Company.Status.SUSPENDED):
        try:
            total += send_company_fleet_alerts(company)
        except Exception:  # one company's failure must not block the others
            logger.exception("Fleet alerts failed for company %s", company.pk)
    return total
