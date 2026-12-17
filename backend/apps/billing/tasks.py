from celery import shared_task

from . import services


@shared_task
def monthly_billing():
    return services.run_monthly_billing()


@shared_task
def overdue_reminders():
    return services.send_overdue_reminders()


@shared_task
def record_vehicle_counts():
    return services.record_vehicle_counts()
