"""PayHere (https://www.payhere.lk) checkout and payment notifications.

Each company uses its own PayHere merchant account, so the money goes straight to
the company. The customer's browser posts a signed form to PayHere; PayHere then
calls notify_url server-to-server, and only that call marks a payment as paid.
"""

import hashlib
import hmac

from django.conf import settings

SANDBOX_URL = "https://sandbox.payhere.lk/pay/checkout"
LIVE_URL = "https://www.payhere.lk/pay/checkout"

STATUS_SUCCESS = "2"
STATUS_PENDING = "0"
STATUS_CANCELLED = "-1"
STATUS_FAILED = "-2"
STATUS_CHARGEDBACK = "-3"


def _md5_upper(value: str) -> str:
    return hashlib.md5(value.encode()).hexdigest().upper()  # noqa: S324 - PayHere's scheme


def format_amount(cents: int) -> str:
    return f"{cents / 100:.2f}"


def checkout_hash(merchant_id: str, order_id: str, amount: str, currency: str, secret: str) -> str:
    return _md5_upper(merchant_id + order_id + amount + currency + _md5_upper(secret))


def notification_signature(data: dict, secret: str) -> str:
    return _md5_upper(
        data.get("merchant_id", "")
        + data.get("order_id", "")
        + data.get("payhere_amount", "")
        + data.get("payhere_currency", "")
        + data.get("status_code", "")
        + _md5_upper(secret)
    )


def verify_notification(data: dict, merchant_id: str, secret: str) -> bool:
    if data.get("merchant_id") != merchant_id:
        return False
    return hmac.compare_digest(notification_signature(data, secret), data.get("md5sig", ""))


def checkout_form(payment, booking, booking_settings, lang: str = "en") -> dict:
    """The form the browser must POST to PayHere."""
    customer = booking.customer
    name = (customer.full_name or customer.user.full_name or "Customer").split(" ", 1)
    amount = format_amount(payment.amount_cents)
    site = settings.SITE_URL_TEMPLATE.format(slug=booking.company.slug)
    back = f"{site}/{lang}/my/bookings/{booking.reference}"
    fields = {
        "merchant_id": booking_settings.payhere_merchant_id,
        "return_url": f"{back}?payment=return",
        "cancel_url": f"{back}?payment=cancelled",
        "notify_url": f"{settings.API_PUBLIC_URL}/api/payments/payhere/notify/",
        "order_id": payment.order_id,
        "items": f"Booking {booking.reference} advance",
        "currency": "LKR",
        "amount": amount,
        "first_name": name[0],
        "last_name": name[1] if len(name) > 1 else "",
        "email": customer.email or customer.user.email,
        "phone": customer.user.phone,
        "address": customer.address or "-",
        "city": "-",
        "country": "Sri Lanka",
        "custom_1": booking.reference,
        "hash": checkout_hash(
            booking_settings.payhere_merchant_id,
            payment.order_id,
            amount,
            "LKR",
            booking_settings.payhere_merchant_secret,
        ),
    }
    return {"action": SANDBOX_URL if booking_settings.payhere_sandbox else LIVE_URL, "fields": fields}
