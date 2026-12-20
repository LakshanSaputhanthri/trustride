"""Booking rules. Every state change goes through these functions, inside a
transaction with the booking row locked, so concurrent requests can't corrupt it."""

import math
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.accounts.models import Membership
from apps.fleet.models import OdometerReading, Vehicle, VehicleDocument
from apps.fleet.services import record_odometer
from apps.payments.models import Payment

from . import notify
from .models import MAX_AGREEMENT_FILES, Booking, BookingAgreementFile, BookingSettings

S = Booking.Status


# --- Pricing --------------------------------------------------------------------


def rental_days(start: datetime, end: datetime) -> int:
    """Charged in 24-hour blocks; any part of a block counts as a day."""
    seconds = (end - start).total_seconds()
    return max(1, math.ceil(seconds / 86400 - 1e-9))


@dataclass
class Quote:
    days: int
    daily_rate_cents: int
    km_limit_per_day: int | None
    included_km: int | None
    extra_km_rate_cents: int
    driver_fee_per_day_cents: int
    deposit_cents: int
    rental_cents: int
    driver_cents: int
    total_cents: int
    advance_due_cents: int

    def as_dict(self):
        return asdict(self)


def make_quote(vehicle: Vehicle, start: datetime, end: datetime, with_driver: bool, bs: BookingSettings) -> Quote:
    days = rental_days(start, end)
    # Vehicles have a full daily rate for each way they are offered, so the driver
    # is part of the rental. driver_cents stays 0; older bookings may still have it.
    rate = vehicle.daily_rate_for(with_driver)
    rental = days * rate
    driver = 0
    total = rental + driver
    advance = max(math.ceil(total * bs.advance_percent / 100), bs.min_advance_cents)
    return Quote(
        days=days,
        daily_rate_cents=rate,
        km_limit_per_day=vehicle.km_limit_per_day,
        included_km=vehicle.km_limit_per_day * days if vehicle.km_limit_per_day else None,
        extra_km_rate_cents=vehicle.extra_km_rate_cents,
        driver_fee_per_day_cents=0,
        deposit_cents=vehicle.deposit_cents,
        rental_cents=rental,
        driver_cents=driver,
        total_cents=total,
        advance_due_cents=min(advance, total),
    )


def _apply_quote(booking: Booking, q: Quote):
    for field in (
        "days",
        "daily_rate_cents",
        "km_limit_per_day",
        "extra_km_rate_cents",
        "driver_fee_per_day_cents",
        "deposit_cents",
        "rental_cents",
        "driver_cents",
        "total_cents",
        "advance_due_cents",
    ):
        setattr(booking, field, getattr(q, field))


# --- Checks ---------------------------------------------------------------------


def check_request(vehicle: Vehicle, start: datetime, end: datetime, with_driver: bool, *, website: bool, bs: BookingSettings):
    """Raise ValidationError (field -> message) if this vehicle can't be booked like this."""
    errors = {}
    if end <= start:
        errors["end_at"] = _("Return must be after pickup.")
    elif website and start < timezone.now() + timedelta(hours=bs.min_lead_hours):
        errors["start_at"] = _("Pickup must be at least %(hours)s hours from now.") % {"hours": bs.min_lead_hours}
    if vehicle.status != Vehicle.Status.ACTIVE or (website and not vehicle.show_on_website):
        errors["vehicle"] = _("This vehicle is not available for booking.")
    if vehicle.driver_option == Vehicle.DriverOption.REQUIRED and not with_driver:
        errors["with_driver"] = _("This vehicle is only rented with a driver.")
    if vehicle.driver_option == Vehicle.DriverOption.SELF_DRIVE and with_driver:
        errors["with_driver"] = _("This vehicle is not available with a driver.")
    if "vehicle" not in errors and end > start:
        problems = vehicle.compliance_problems(until=timezone.localdate(end))
        if problems:
            names = ", ".join(
                str(VehicleDocument.DocType(p.split(":")[0]).label) for p in problems
            )
            errors["vehicle"] = _(
                "This vehicle can't be rented for these dates: %(docs)s not valid."
            ) % {"docs": names}
    if errors:
        raise ValidationError(errors)


def release_expired_holds(vehicle: Vehicle | None = None) -> int:
    """Free vehicles whose payment hold ran out.

    - Waiting for online payment → back to draft; the customer can check out again.
    - Bank slip still unchecked → stays in review but stops blocking, and staff are told.
    """
    now = timezone.now()
    qs = Booking.objects.filter(blocks_vehicle=True, hold_until__lt=now)
    if vehicle is not None:
        qs = qs.filter(vehicle=vehicle)
    count = 0
    for b in qs.filter(status=S.PENDING_PAYMENT):
        Booking.objects.filter(pk=b.pk, status=S.PENDING_PAYMENT).update(
            status=S.DRAFT, blocks_vehicle=False, hold_until=None, updated_at=now
        )
        Payment.objects.filter(booking=b, status=Payment.Status.PENDING).update(status=Payment.Status.CANCELLED)
        count += 1
    for b in qs.filter(status=S.PAYMENT_REVIEW):
        b.blocks_vehicle = False
        b.hold_until = None
        b.needs_attention = True
        b.attention_note = _("The hold expired before the bank slip was checked. The vehicle is no longer reserved.")
        b.save(update_fields=["blocks_vehicle", "hold_until", "needs_attention", "attention_note", "updated_at"])
        notify.needs_attention(b)
        count += 1
    return count


def is_available(vehicle: Vehicle, start: datetime, end: datetime, exclude: Booking | None = None) -> bool:
    qs = Booking.objects.filter(vehicle=vehicle, blocks_vehicle=True, start_at__lt=end, end_at__gt=start)
    if exclude is not None:
        qs = qs.exclude(pk=exclude.pk)
    return not qs.exists()


def busy_periods(vehicle: Vehicle, start: datetime, end: datetime) -> list[dict]:
    """When the vehicle is taken (no customer details), for availability calendars."""
    release_expired_holds(vehicle)
    return list(
        Booking.objects.filter(vehicle=vehicle, blocks_vehicle=True, start_at__lt=end, end_at__gt=start)
        .order_by("start_at")
        .values("start_at", "end_at")
    )


def _not_available():
    return ValidationError({"vehicle": _("This vehicle is already booked for some of these dates.")})


def _block(booking: Booking, hold_until):
    """Reserve the vehicle (and driver). The database refuses overlaps."""
    booking.blocks_vehicle = True
    booking.hold_until = hold_until
    try:
        with transaction.atomic():
            booking.save()
    except IntegrityError as exc:
        booking.blocks_vehicle = False
        booking.hold_until = None
        raise _not_available() from exc


def _locked(booking: Booking) -> Booking:
    return Booking.objects.select_for_update().select_related("vehicle", "customer__user", "company").get(pk=booking.pk)


def _expect(booking: Booking, *statuses):
    if booking.status not in statuses:
        raise ValidationError(
            {"status": _("Not possible while the booking is '%(status)s'.") % {"status": booking.get_status_display()}}
        )


# --- Drafts and checkout ----------------------------------------------------------


def draft_expires_at(booking: Booking, bs: BookingSettings) -> datetime | None:
    """When an unpaid website draft expires: draft_expiry_minutes after it was last
    changed. A draft whose bank slip was rejected gets the bank-slip time instead, so
    the customer has a fair chance to pay again. Office drafts don't time out."""
    if booking.status != S.DRAFT or booking.source != Booking.Source.WEBSITE:
        return None
    if any(p.status == Payment.Status.SUCCEEDED for p in booking.payments.all()):
        return None  # money is in: never expire it automatically
    rejected = any(p.status == Payment.Status.REJECTED for p in booking.payments.all())
    wait = timedelta(hours=bs.bank_slip_hold_hours) if rejected else timedelta(minutes=bs.draft_expiry_minutes)
    return booking.updated_at + wait


def _expect_fresh(booking: Booking, bs: BookingSettings):
    expires = draft_expires_at(booking, bs)
    if expires is not None and expires <= timezone.now():
        raise ValidationError(
            {"status": _("This booking expired because it wasn't paid in time. Please book again.")}
        )


@transaction.atomic
def create_draft(
    *,
    company,
    customer,
    vehicle: Vehicle,
    start_at,
    end_at,
    with_driver: bool,
    source=Booking.Source.WEBSITE,
    created_by=None,
    **details,
) -> Booking:
    bs = BookingSettings.for_company(company)
    if vehicle.driver_option == Vehicle.DriverOption.REQUIRED:
        with_driver = True
    check_request(vehicle, start_at, end_at, with_driver, website=source == Booking.Source.WEBSITE, bs=bs)
    booking = Booking(
        company=company,
        customer=customer,
        vehicle=vehicle,
        start_at=start_at,
        end_at=end_at,
        with_driver=with_driver,
        source=source,
        created_by=created_by,
        **{k: v for k, v in details.items() if k in ("pickup_location", "dropoff_location", "customer_note", "internal_note")},
    )
    _apply_quote(booking, make_quote(vehicle, start_at, end_at, with_driver, bs))
    booking.save()
    return booking


@transaction.atomic
def update_draft(booking: Booking, **changes) -> Booking:
    booking = _locked(booking)
    _expect(booking, S.DRAFT)
    _expect_fresh(booking, BookingSettings.for_company(booking.company))
    for key in ("vehicle", "start_at", "end_at", "with_driver", "pickup_location", "dropoff_location", "customer_note"):
        if key in changes:
            setattr(booking, key, changes[key])
    bs = BookingSettings.for_company(booking.company)
    if booking.vehicle.driver_option == Vehicle.DriverOption.REQUIRED:
        booking.with_driver = True
    check_request(
        booking.vehicle, booking.start_at, booking.end_at, booking.with_driver,
        website=booking.source == Booking.Source.WEBSITE, bs=bs,
    )
    _apply_quote(booking, make_quote(booking.vehicle, booking.start_at, booking.end_at, booking.with_driver, bs))
    booking.save()
    return booking


@transaction.atomic
def checkout(booking: Booking) -> Booking:
    """Reserve the vehicle for a short time while the customer pays the advance.
    Re-checks rules and re-prices, since a draft may be days old."""
    booking = _locked(booking)
    bs = BookingSettings.for_company(booking.company)
    if booking.status == S.PENDING_PAYMENT and booking.blocks_vehicle:
        booking.hold_until = timezone.now() + timedelta(minutes=bs.payment_hold_minutes)
        booking.save(update_fields=["hold_until", "updated_at"])
        return booking
    _expect(booking, S.DRAFT)
    _expect_fresh(booking, bs)
    check_request(
        booking.vehicle, booking.start_at, booking.end_at, booking.with_driver,
        website=booking.source == Booking.Source.WEBSITE, bs=bs,
    )
    _apply_quote(booking, make_quote(booking.vehicle, booking.start_at, booking.end_at, booking.with_driver, bs))
    release_expired_holds(booking.vehicle)
    booking.status = S.PENDING_PAYMENT
    booking.submitted_at = timezone.now()
    _block(booking, timezone.now() + timedelta(minutes=bs.payment_hold_minutes))
    return booking


def _confirm(booking: Booking):
    booking.status = S.CONFIRMED
    booking.confirmed_at = timezone.now()
    booking.hold_until = None
    booking.save()
    notify.booking_confirmed(booking)


def _flag(booking: Booking, note: str):
    booking.needs_attention = True
    booking.attention_note = note
    booking.save()
    notify.needs_attention(booking)


def _on_payment_received(booking: Booking):
    """Move the booking forward once the advance is covered. Idempotent."""
    if booking.status in (S.CANCELLED, S.EXPIRED):
        booking.refund_due_cents = booking.paid_cents()
        _flag(booking, _("A payment arrived for a cancelled or expired booking. Refund it."))
        return
    if booking.cancel_requested_at:
        # The customer already asked to cancel and the vehicle was freed: don't take it back.
        _flag(booking, _("A payment arrived after the customer asked to cancel. Cancel the booking and refund it."))
        return
    if booking.status not in (S.DRAFT, S.PENDING_PAYMENT, S.PAYMENT_REVIEW):
        booking.save()
        return
    if booking.paid_cents() < booking.advance_due_cents:
        booking.save()
        return
    if not booking.blocks_vehicle:
        try:
            _block(booking, None)
        except ValidationError:
            booking.status = S.PENDING_APPROVAL
            _flag(
                booking,
                _(
                    "The advance was paid after the hold expired and the vehicle has since been "
                    "booked by someone else. Offer another vehicle or refund."
                ),
            )
            return
    booking.hold_until = None
    if booking.with_driver:
        booking.status = S.PENDING_APPROVAL
        booking.save()
        notify.advance_received_awaiting_approval(booking)
    else:
        _confirm(booking)


# --- Payments -------------------------------------------------------------------


@transaction.atomic
def start_online_payment(booking: Booking) -> Payment:
    """Checkout (if needed) and create a pending PayHere payment for the advance due."""
    booking = checkout(booking) if booking.status in (S.DRAFT, S.PENDING_PAYMENT) else _locked(booking)
    _expect(booking, S.PENDING_PAYMENT)
    bs = BookingSettings.for_company(booking.company)
    if not bs.payhere_ready:
        raise ValidationError({"method": _("Online payment is not available. Please pay by bank transfer.")})
    customer = booking.customer
    if not (customer.email or customer.user.email):
        raise ValidationError({"email": _("Add your email address before paying online.")})
    amount = booking.advance_due_cents - booking.paid_cents()
    Payment.objects.filter(booking=booking, status=Payment.Status.PENDING).update(status=Payment.Status.CANCELLED)
    return Payment.objects.create(
        company=booking.company,
        booking=booking,
        kind=Payment.Kind.ADVANCE,
        method=Payment.Method.PAYHERE,
        amount_cents=amount,
    )


@transaction.atomic
def payhere_result(payment: Payment, *, succeeded: bool, gateway_ref: str, payload: dict):
    """Apply a verified PayHere notification. Safe to receive more than once."""
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    booking = _locked(payment.booking)
    payment.gateway_payload = payload
    if payment.status == Payment.Status.SUCCEEDED:
        payment.save(update_fields=["gateway_payload", "updated_at"])
        return
    payment.gateway_ref = gateway_ref
    if succeeded:
        payment.status = Payment.Status.SUCCEEDED
        payment.received_at = timezone.now()
        payment.save()
        _on_payment_received(booking)
    else:
        if payment.status in (Payment.Status.PENDING, Payment.Status.CANCELLED):
            payment.status = Payment.Status.FAILED
        payment.save()


@transaction.atomic
def submit_bank_slip(booking: Booking, slip, amount_cents: int | None = None) -> Payment:
    if booking.status in (S.DRAFT, S.PENDING_PAYMENT):
        booking = checkout(booking)
    else:
        booking = _locked(booking)
    _expect(booking, S.PENDING_PAYMENT)
    bs = BookingSettings.for_company(booking.company)
    due = booking.advance_due_cents - booking.paid_cents()
    Payment.objects.filter(booking=booking, status=Payment.Status.PENDING).update(status=Payment.Status.CANCELLED)
    payment = Payment.objects.create(
        company=booking.company,
        booking=booking,
        kind=Payment.Kind.ADVANCE,
        method=Payment.Method.BANK_SLIP,
        status=Payment.Status.REVIEW,
        amount_cents=amount_cents or due,
        slip=slip,
    )
    booking.status = S.PAYMENT_REVIEW
    booking.hold_until = timezone.now() + timedelta(hours=bs.bank_slip_hold_hours)
    booking.save()
    notify.slip_received(booking)
    return payment


@transaction.atomic
def review_payment(payment: Payment, *, approve: bool, user, note: str = "") -> Payment:
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.status != Payment.Status.REVIEW:
        raise ValidationError({"payment": _("This payment has already been reviewed.")})
    booking = _locked(payment.booking)
    payment.reviewed_by = user
    payment.reviewed_at = timezone.now()
    payment.note = note
    if approve:
        payment.status = Payment.Status.SUCCEEDED
        payment.received_at = payment.reviewed_at
        payment.save()
        if booking.needs_attention and booking.status == S.PAYMENT_REVIEW:
            booking.needs_attention = False
            booking.attention_note = ""
        _on_payment_received(booking)
    else:
        payment.status = Payment.Status.REJECTED
        payment.save()
        if booking.status == S.PAYMENT_REVIEW:
            booking.status = S.DRAFT
            booking.blocks_vehicle = False
            booking.hold_until = None
            booking.needs_attention = False
            booking.attention_note = ""
            booking.save()
        notify.slip_rejected(booking, note)
    return payment


OFFICE_METHODS = (Payment.Method.CASH, Payment.Method.CARD, Payment.Method.BANK_TRANSFER)


@transaction.atomic
def record_payment(booking: Booking, *, kind: str, method: str, amount_cents: int, user, note: str = "") -> Payment:
    """Money taken or paid back at the office."""
    if method not in OFFICE_METHODS:
        raise ValidationError({"method": _("Use cash, card or bank transfer for office payments.")})
    if amount_cents <= 0:
        raise ValidationError({"amount_cents": _("Enter an amount.")})
    if kind == Payment.Kind.ADVANCE and booking.status == S.DRAFT:
        booking = checkout(booking)
    booking = _locked(booking)
    if booking.status == S.EXPIRED:
        raise ValidationError({"status": _("This booking has expired.")})
    if kind == Payment.Kind.REFUND and amount_cents > booking.paid_cents():
        raise ValidationError({"amount_cents": _("You can't refund more than was paid.")})
    payment = Payment.objects.create(
        company=booking.company,
        booking=booking,
        kind=kind,
        method=method,
        status=Payment.Status.SUCCEEDED,
        received_at=timezone.now(),
        amount_cents=amount_cents,
        recorded_by=user,
        note=note,
    )
    if kind == Payment.Kind.REFUND:
        booking.refund_due_cents = max(0, booking.refund_due_cents - amount_cents)
        booking.save()
    elif kind in (Payment.Kind.ADVANCE, Payment.Kind.BALANCE):
        _on_payment_received(booking)
    return payment


# --- Driver and confirmation ------------------------------------------------------


def _validate_driver(booking: Booking, driver):
    from apps.drivers.models import DriverProfile
    from apps.drivers.services import leaves_overlapping

    ok = Membership.objects.filter(
        company=booking.company, user=driver, role=Membership.Role.DRIVER, is_active=True
    ).exists()
    if not ok:
        raise ValidationError({"driver": _("Choose an active driver of this company.")})
    # Lock the driver so leave can't be added between this check and the save.
    type(driver).objects.select_for_update().filter(pk=driver.pk).first()
    if leaves_overlapping(booking.company, driver, booking.start_at, booking.end_at).exists():
        raise ValidationError({"driver": _("This driver is on leave during this trip.")})
    profile = DriverProfile.objects.for_company(booking.company).filter(user=driver).first()
    if profile and profile.licence_expires_on and profile.licence_expires_on < timezone.localtime(booking.end_at).date():
        raise ValidationError({"driver": _("This driver's licence expires before the trip ends.")})


def _save_with_driver(booking: Booking, driver):
    previous = booking.driver if booking.driver_id and booking.driver_id != driver.pk else None
    unchanged = booking.driver_id == driver.pk
    booking.driver = driver
    try:
        with transaction.atomic():
            booking.save()
    except IntegrityError as exc:
        raise ValidationError({"driver": _("This driver already has a trip at this time.")}) from exc
    if not unchanged:
        notify.driver_assigned(booking, driver)
    if previous is not None:
        notify.driver_removed(booking, previous)


@transaction.atomic
def approve(booking: Booking, *, driver=None, user=None) -> Booking:
    """Confirm a booking waiting for staff (driver bookings, or ones flagged for attention)."""
    booking = _locked(booking)
    _expect(booking, S.PENDING_APPROVAL)
    _expect_no_cancel_request(booking)
    if booking.with_driver:
        if driver is None:
            raise ValidationError({"driver": _("Assign a driver to confirm this booking.")})
        _validate_driver(booking, driver)
    if not booking.blocks_vehicle:
        _block(booking, None)  # raises if the vehicle is still taken
    if driver is not None:
        _save_with_driver(booking, driver)
    booking.needs_attention = False
    booking.attention_note = ""
    _confirm(booking)
    return booking


@transaction.atomic
def assign_driver(booking: Booking, *, driver) -> Booking:
    booking = _locked(booking)
    _expect(booking, S.PENDING_APPROVAL, S.CONFIRMED, S.ONGOING)
    if not booking.with_driver:
        raise ValidationError({"driver": _("This booking is without a driver.")})
    _validate_driver(booking, driver)
    _save_with_driver(booking, driver)
    return booking


# --- Trip -----------------------------------------------------------------------

AGREEMENT_STATUSES = (S.CONFIRMED, S.ONGOING, S.COMPLETED)


@transaction.atomic
def add_agreement_files(booking: Booking, files, *, user) -> list[BookingAgreementFile]:
    """Attach photos/scans of the signed rental agreement (taken at pickup)."""
    booking = _locked(booking)
    _expect(booking, *AGREEMENT_STATUSES)
    if booking.agreement_files.count() + len(files) > MAX_AGREEMENT_FILES:
        raise ValidationError(
            {"agreement": _("A booking can have up to %(n)s agreement files.") % {"n": MAX_AGREEMENT_FILES}}
        )
    return [
        BookingAgreementFile.objects.create(
            company=booking.company, booking=booking, file=f, original_name=f.name[:200], uploaded_by=user
        )
        for f in files
    ]


def remove_agreement_file(item: BookingAgreementFile):
    item.file.delete(save=False)
    item.delete()


@transaction.atomic
def start_trip(booking: Booking, *, odometer_km: int, user) -> Booking:
    booking = _locked(booking)
    _expect(booking, S.CONFIRMED)
    _expect_no_cancel_request(booking)
    if booking.with_driver and booking.driver_id is None:
        raise ValidationError({"driver": _("Assign a driver before the trip starts.")})
    record_odometer(
        booking.vehicle, odometer_km, source=OdometerReading.Source.TRIP_START, user=user,
        note=f"booking {booking.reference}",
    )
    booking.start_odometer_km = odometer_km
    booking.status = S.ONGOING
    booking.started_at = timezone.now()
    booking.save()
    return booking


@transaction.atomic
def complete_trip(
    booking: Booking, *, odometer_km: int, user, extra_charges_cents: int = 0,
    extra_charges_note: str = "", discount_cents: int = 0,
) -> Booking:
    booking = _locked(booking)
    _expect(booking, S.ONGOING)
    if odometer_km < (booking.start_odometer_km or 0):
        raise ValidationError({"odometer_km": _("Return reading is lower than the pickup reading.")})
    record_odometer(
        booking.vehicle, odometer_km, source=OdometerReading.Source.TRIP_END, user=user,
        note=f"booking {booking.reference}",
    )
    driven = odometer_km - (booking.start_odometer_km or 0)
    allowed = booking.km_limit_per_day * booking.days if booking.km_limit_per_day else None
    booking.end_odometer_km = odometer_km
    booking.extra_km = max(0, driven - allowed) if allowed is not None else 0
    booking.extra_km_cents = booking.extra_km * booking.extra_km_rate_cents
    booking.extra_charges_cents = extra_charges_cents
    booking.extra_charges_note = extra_charges_note
    booking.discount_cents = discount_cents
    booking.status = S.COMPLETED
    booking.completed_at = timezone.now()
    booking.blocks_vehicle = False  # vehicle is back; free it even if returned early
    booking.save()
    notify.trip_completed(booking)
    return booking


# --- Cancellation and expiry ---------------------------------------------------------


@transaction.atomic
def cancel(booking: Booking, *, user, reason: str = "", by_customer: bool) -> Booking:
    booking = _locked(booking)
    _expect(booking, *Booking.CANCELLABLE)
    now = timezone.now()
    if by_customer and booking.start_at <= now:
        raise ValidationError({"status": _("The pickup time has passed. Please contact us to cancel.")})
    paid = booking.paid_cents()
    if paid and by_customer:
        booking.refund_due_cents = _policy_refund(booking, paid, now)
    elif booking.cancel_requested_at:
        # Finishing a customer's request: the refund follows the policy at the time they asked.
        booking.refund_due_cents = _policy_refund(booking, paid, booking.cancel_requested_at)
        booking.needs_attention = False
        booking.attention_note = ""
    else:
        booking.refund_due_cents = paid  # staff cancellations refund in full by default
    Payment.objects.filter(
        booking=booking, status__in=[Payment.Status.PENDING, Payment.Status.REVIEW]
    ).update(status=Payment.Status.CANCELLED)
    booking.status = S.CANCELLED
    booking.blocks_vehicle = False
    booking.hold_until = None
    booking.cancelled_at = now
    booking.cancelled_by = user
    booking.cancel_reason = reason
    booking.save()
    notify.booking_cancelled(booking, by_customer)
    if booking.driver_id:
        notify.driver_removed(booking, booking.driver)
    return booking


def _policy_refund(booking: Booking, paid: int, when) -> int:
    """Full refund if cancelled at least free_cancellation_hours before pickup, else none."""
    bs = BookingSettings.for_company(booking.company)
    hours_before = (booking.start_at - when).total_seconds() / 3600
    return paid if hours_before >= bs.free_cancellation_hours else 0


def _expect_no_cancel_request(booking: Booking):
    if booking.cancel_requested_at:
        raise ValidationError({"status": _("The customer asked to cancel this booking. Cancel it instead.")})


@transaction.atomic
def request_cancel(booking: Booking, *, user, reason: str = "") -> Booking:
    """Customer cancels. Unpaid bookings are cancelled at once. Once money is in (or a
    bank slip is waiting), the booking is never cancelled automatically: the customer's
    request frees the vehicle for others straight away, and staff cancel it by hand."""
    booking = _locked(booking)
    if booking.status in (S.DRAFT, S.PENDING_PAYMENT) and not booking.paid_cents():
        return cancel(booking, user=user, reason=reason, by_customer=True)
    _expect(booking, S.PAYMENT_REVIEW, S.PENDING_APPROVAL, S.CONFIRMED)
    if booking.cancel_requested_at:
        raise ValidationError({"status": _("You have already asked to cancel this booking.")})
    now = timezone.now()
    if booking.start_at <= now:
        raise ValidationError({"status": _("The pickup time has passed. Please contact us to cancel.")})
    booking.cancel_requested_at = now
    booking.cancel_request_reason = reason
    booking.blocks_vehicle = False  # free for the next customer
    booking.hold_until = None
    booking.refund_due_cents = _policy_refund(booking, booking.paid_cents(), now)
    booking.needs_attention = True
    booking.attention_note = _("The customer asked to cancel. The vehicle is free again: cancel the booking and settle the refund.")
    booking.save()
    notify.cancel_requested(booking)
    return booking


def expire_old_drafts(company) -> int:
    """Expire unpaid website drafts (see draft_expires_at) and any draft whose pickup
    time has passed."""
    from django.db.models import Exists, OuterRef, Q

    bs = BookingSettings.for_company(company)
    now = timezone.now()
    rejected = Exists(Payment.objects.filter(booking=OuterRef("pk"), status=Payment.Status.REJECTED))
    paid = Exists(Payment.objects.filter(booking=OuterRef("pk"), status=Payment.Status.SUCCEEDED))
    website = Q(source=Booking.Source.WEBSITE) & ~paid
    stale = website & (
        (Q(updated_at__lt=now - timedelta(minutes=bs.draft_expiry_minutes)) & ~rejected)
        | (Q(updated_at__lt=now - timedelta(hours=bs.bank_slip_hold_hours)) & rejected)
    )
    return (
        Booking.objects.for_company(company)
        .filter(status=S.DRAFT)
        .filter(stale | Q(start_at__lt=now))
        .update(status=S.EXPIRED, updated_at=now)
    )
