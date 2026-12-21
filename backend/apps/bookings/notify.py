"""Messages about bookings. Customer messages go by SMS (always) and email (when we
have an address), in the customer's language. Staff get in-app notifications plus
email via the notifications app. Everything is sent after the transaction commits."""

from django.conf import settings
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.notifications.models import Notification
from apps.notifications.services import company_admins, notify
from apps.notifications.tasks import send_email_task, send_sms_task


def _rs(cents: int) -> str:
    return f"Rs {cents / 100:,.2f}"


def _when(dt) -> str:
    return timezone.localtime(dt).strftime("%d %b %Y %I:%M %p")


def booking_url(booking, lang: str) -> str:
    site = settings.SITE_URL_TEMPLATE.format(slug=booking.company.slug)
    return f"{site}/{lang}/booking/{booking.reference}?key={booking.guest_key}"


def _to_customer(booking, sms_text, email_subject=None, email_body=None):
    """sms_text / email_* are callables run in the customer's language."""
    user = booking.customer.user
    lang = user.preferred_language
    with translation.override(lang):
        sms = sms_text()
        subject = email_subject() if email_subject else None
        body = email_body() if email_body else None
    email = booking.customer.email or user.email

    def send():
        send_sms_task.delay(user.phone, sms)
        if subject and email:
            send_email_task.delay(email, subject, body)

    transaction.on_commit(send)


def _to_admins(booking, kind, level, render):
    company = booking.company
    transaction.on_commit(
        lambda: notify(
            company,
            company_admins(company),
            kind=kind,
            level=level,
            render=render,
            link=f"/bookings/{booking.pk}",
            data={"booking_id": booking.pk, "reference": booking.reference},
            dedupe_key=f"booking:{booking.pk}:{kind}",
        )
    )


def _summary(booking) -> str:
    v = booking.vehicle
    lines = [
        _("Booking: %(ref)s") % {"ref": booking.reference},
        _("Vehicle: %(make)s %(model)s") % {"make": v.make, "model": v.model},
        _("Pickup: %(when)s") % {"when": _when(booking.start_at)},
        _("Return: %(when)s") % {"when": _when(booking.end_at)},
    ]
    if booking.pickup_location:
        lines.append(_("Pickup location: %(place)s") % {"place": booking.pickup_location})
    if booking.with_driver:
        lines.append(_("With driver"))
        if booking.driver:
            lines.append(
                _("Driver: %(name)s (%(phone)s)")
                % {"name": booking.driver.full_name or "-", "phone": booking.driver.phone}
            )
    lines += [
        _("Total: %(amount)s") % {"amount": _rs(booking.grand_total_cents)},
        _("Paid: %(amount)s") % {"amount": _rs(booking.paid_cents())},
        _("Balance: %(amount)s") % {"amount": _rs(booking.balance_cents())},
    ]
    if booking.deposit_cents:
        lines.append(
            _("Refundable deposit due at pickup: %(amount)s") % {"amount": _rs(booking.deposit_cents)}
        )
    return "\n".join(lines)


def receipt(booking) -> str:
    """A plain-text receipt: who, what, and every payment received so far."""
    from apps.payments.models import Payment

    c = booking.company
    head = [c.name]
    head += [x for x in (c.address.strip(), c.phone, c.email) if x]
    lines = [
        *head,
        "",
        _("RECEIPT - booking %(ref)s") % {"ref": booking.reference},
        _("Date: %(when)s") % {"when": _when(timezone.now())},
        _("Customer: %(name)s (%(phone)s)")
        % {"name": booking.customer.full_name or booking.customer.user.full_name or "-", "phone": booking.customer.user.phone},
        "",
        _summary(booking),
        "",
        _("Payments received:"),
    ]
    paid = booking.payments.filter(status=Payment.Status.SUCCEEDED).order_by("received_at", "pk")
    for p in paid:
        lines.append(
            "  "
            + _("%(date)s  %(kind)s - %(method)s  %(amount)s")
            % {
                "date": _when(p.received_at or p.created_at),
                "kind": p.get_kind_display(),
                "method": p.get_method_display(),
                "amount": _rs(p.amount_cents),
            }
        )
    if not paid:
        lines.append("  -")
    return "\n".join(lines)


# --- Customer -------------------------------------------------------------------


def booking_confirmed(booking):
    company = booking.company.name
    _to_customer(
        booking,
        lambda: _("%(company)s: booking %(ref)s is confirmed. Pickup %(when)s.")
        % {"company": company, "ref": booking.reference, "when": _when(booking.start_at)},
        lambda: _("[%(company)s] Booking %(ref)s confirmed") % {"company": company, "ref": booking.reference},
        lambda: _("Your booking is confirmed. Here is your receipt.")
        + "\n\n"
        + receipt(booking)
        + "\n\n"
        + _("See your booking: %(url)s") % {"url": booking_url(booking, translation.get_language())},
    )
    _to_admins(
        booking,
        "booking_confirmed",
        Notification.Level.INFO,
        lambda: (
            _("Booking confirmed: %(ref)s") % {"ref": booking.reference},
            _summary(booking),
        ),
    )


def advance_received_awaiting_approval(booking):
    company = booking.company.name
    _to_customer(
        booking,
        lambda: _(
            "%(company)s: we received your advance for booking %(ref)s. We will confirm "
            "your driver shortly."
        )
        % {"company": company, "ref": booking.reference},
    )
    _to_admins(
        booking,
        "booking_needs_approval",
        Notification.Level.WARNING,
        lambda: (
            _("Driver booking to confirm: %(ref)s") % {"ref": booking.reference},
            _("Assign a driver and confirm this booking.") + "\n\n" + _summary(booking),
        ),
    )


def slip_received(booking):
    _to_admins(
        booking,
        "bank_slip_received",
        Notification.Level.WARNING,
        lambda: (
            _("Bank slip to check: %(ref)s") % {"ref": booking.reference},
            _("Check the slip and approve or reject the payment."),
        ),
    )


def slip_rejected(booking, reason: str):
    company = booking.company.name
    _to_customer(
        booking,
        lambda: _(
            "%(company)s: the bank slip for booking %(ref)s was not accepted. %(reason)s "
            "Please pay again to confirm your booking."
        )
        % {"company": company, "ref": booking.reference, "reason": reason},
    )


def booking_cancelled(booking, by_customer: bool):
    company = booking.company.name

    def sms():
        text = _("%(company)s: booking %(ref)s has been cancelled.") % {
            "company": company,
            "ref": booking.reference,
        }
        if booking.refund_due_cents:
            text += " " + _("Refund due: %(amount)s.") % {"amount": _rs(booking.refund_due_cents)}
        return text

    _to_customer(booking, sms)
    if by_customer:
        _to_admins(
            booking,
            "booking_cancelled",
            Notification.Level.WARNING if booking.refund_due_cents else Notification.Level.INFO,
            lambda: (
                _("Customer cancelled: %(ref)s") % {"ref": booking.reference},
                (_("Refund due: %(amount)s.") % {"amount": _rs(booking.refund_due_cents)})
                if booking.refund_due_cents
                else "",
            ),
        )


def cancel_requested(booking):
    company = booking.company.name
    _to_customer(
        booking,
        lambda: _("%(company)s: we got your request to cancel booking %(ref)s. We will confirm it soon.")
        % {"company": company, "ref": booking.reference},
    )
    _to_admins(
        booking,
        "booking_cancel_requested",
        Notification.Level.WARNING,
        lambda: (
            _("Customer asked to cancel: %(ref)s") % {"ref": booking.reference},
            booking.cancel_request_reason
            or (_("Refund due: %(amount)s.") % {"amount": _rs(booking.refund_due_cents)} if booking.refund_due_cents else ""),
        ),
    )


def needs_attention(booking):
    _to_admins(
        booking,
        "booking_attention",
        Notification.Level.DANGER,
        lambda: (
            _("Booking needs attention: %(ref)s") % {"ref": booking.reference},
            booking.attention_note,
        ),
    )


def trip_completed(booking):
    company = booking.company.name
    _to_customer(
        booking,
        lambda: _("%(company)s: thank you! Booking %(ref)s is complete. Balance: %(amount)s.")
        % {"company": company, "ref": booking.reference, "amount": _rs(booking.balance_cents())},
        lambda: _("[%(company)s] Booking %(ref)s completed") % {"company": company, "ref": booking.reference},
        lambda: _("Thank you for travelling with us.") + "\n\n" + _summary(booking),
    )


# --- Drivers ----------------------------------------------------------------------
# Drivers get an in-app notice (driver portal) and an SMS, in their own language.


def _to_driver(booking, driver, kind, level, render, sms_text):
    company = booking.company

    def send():
        notify(
            company,
            [driver],
            kind=kind,
            level=level,
            render=render,
            link=f"/trips/{booking.reference}",
            data={"booking_id": booking.pk, "reference": booking.reference},
            email=False,
        )
        with translation.override(driver.preferred_language):
            text = sms_text()
        send_sms_task.delay(driver.phone, text)

    transaction.on_commit(send)


def driver_assigned(booking, driver):
    vehicle = booking.vehicle
    params = lambda: {  # noqa: E731 - evaluated in the driver's language
        "company": booking.company.name,
        "ref": booking.reference,
        "when": _when(booking.start_at),
        "reg": vehicle.registration_no,
        "place": booking.pickup_location or "-",
    }
    _to_driver(
        booking,
        driver,
        "trip_assigned",
        Notification.Level.INFO,
        lambda: (
            _("New trip %(ref)s on %(when)s") % params(),
            _("Vehicle %(reg)s. Pickup: %(place)s.") % params(),
        ),
        lambda: _("%(company)s: new trip %(ref)s on %(when)s, vehicle %(reg)s, pickup %(place)s.") % params(),
    )


def driver_removed(booking, driver):
    params = lambda: {"company": booking.company.name, "ref": booking.reference, "when": _when(booking.start_at)}  # noqa: E731
    _to_driver(
        booking,
        driver,
        "trip_removed",
        Notification.Level.WARNING,
        lambda: (_("Trip %(ref)s removed") % params(), _("You are no longer assigned to the trip on %(when)s.") % params()),
        lambda: _("%(company)s: you are no longer assigned to trip %(ref)s on %(when)s.") % params(),
    )
