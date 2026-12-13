from celery import shared_task
from django.core.mail import send_mail

from apps.core.sms import send_sms


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_sms_task(phone: str, message: str):
    send_sms(phone, message)


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_email_task(to: str, subject: str, body: str):
    send_mail(subject, body, None, [to])
