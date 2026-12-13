import logging

from django.conf import settings
from django.http import Http404, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.bookings import services
from apps.bookings.models import BookingSettings

from . import payhere
from .models import Payment

logger = logging.getLogger("apps.payments")


def _handle(data: dict) -> HttpResponse:
    payment = (
        Payment.objects.select_related("booking", "company")
        .filter(order_id=data.get("order_id", ""), method=Payment.Method.PAYHERE)
        .first()
    )
    if payment is None:
        logger.warning("PayHere notify for unknown order %s", data.get("order_id"))
        return HttpResponse(status=404)
    bs = BookingSettings.for_company(payment.company)
    if not payhere.verify_notification(data, bs.payhere_merchant_id, bs.payhere_merchant_secret):
        logger.warning("PayHere notify with bad signature for order %s", payment.order_id)
        return HttpResponse(status=400)
    if data.get("payhere_currency") != "LKR" or data.get("payhere_amount") != payhere.format_amount(payment.amount_cents):
        logger.error("PayHere amount mismatch for order %s: %s", payment.order_id, data)
        return HttpResponse(status=400)

    code = data.get("status_code")
    if code == payhere.STATUS_SUCCESS:
        services.payhere_result(payment, succeeded=True, gateway_ref=data.get("payment_id", ""), payload=data)
    elif code in (payhere.STATUS_CANCELLED, payhere.STATUS_FAILED, payhere.STATUS_CHARGEDBACK):
        services.payhere_result(payment, succeeded=False, gateway_ref=data.get("payment_id", ""), payload=data)
    return HttpResponse("OK")


@csrf_exempt
@require_POST
def payhere_notify(request):
    """Server-to-server call from PayHere. The signature proves it came from PayHere."""
    return _handle(request.POST.dict())


@csrf_exempt
@require_POST
def payhere_simulate(request, order_id):
    """DEBUG only: pretend PayHere reported a successful payment (local testing, where
    PayHere can't reach localhost)."""
    if not settings.DEBUG:
        raise Http404
    payment = Payment.objects.select_related("company").filter(order_id=order_id).first()
    if payment is None:
        raise Http404
    bs = BookingSettings.for_company(payment.company)
    data = {
        "merchant_id": bs.payhere_merchant_id,
        "order_id": order_id,
        "payment_id": "SIMULATED",
        "payhere_amount": payhere.format_amount(payment.amount_cents),
        "payhere_currency": "LKR",
        "status_code": payhere.STATUS_SUCCESS,
    }
    data["md5sig"] = payhere.notification_signature(data, bs.payhere_merchant_secret)
    return _handle(data)
