from celery import shared_task
from django.utils import translation
from django.utils.translation import gettext as _

from apps.core.sms import send_sms


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_otp_sms(phone: str, code: str, company_name: str = "", language: str = "en"):
    with translation.override(language):
        sender = company_name or "TrustRide"
        message = _("%(sender)s login code: %(code)s. Do not share this code.") % {
            "sender": sender,
            "code": code,
        }
    send_sms(phone, message)
