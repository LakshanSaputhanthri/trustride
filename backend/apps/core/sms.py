"""Pluggable SMS sending. Select with settings.SMS_BACKEND ("console" or "notifylk")."""

import json
import logging
import urllib.parse
import urllib.request

from django.conf import settings

logger = logging.getLogger("apps.sms")


def _console(phone: str, message: str) -> None:
    logger.info("SMS to %s: %s", phone, message)


def _notifylk(phone: str, message: str) -> None:
    # Notify.lk expects the number without '+', e.g. 94771234567.
    params = urllib.parse.urlencode(
        {
            "user_id": settings.NOTIFYLK_USER_ID,
            "api_key": settings.NOTIFYLK_API_KEY,
            "sender_id": settings.NOTIFYLK_SENDER_ID,
            "to": phone.lstrip("+"),
            "message": message,
        }
    )
    with urllib.request.urlopen(f"https://app.notify.lk/api/v1/send?{params}", timeout=10) as resp:
        body = json.loads(resp.read() or b"{}")
    if body.get("status") != "success":
        raise RuntimeError(f"Notify.lk send failed: {body}")


_BACKENDS = {"console": _console, "notifylk": _notifylk}


def send_sms(phone: str, message: str) -> None:
    _BACKENDS[settings.SMS_BACKEND](phone, message)
