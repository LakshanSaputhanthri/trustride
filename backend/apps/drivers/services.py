from datetime import date, datetime, timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

from apps.accounts.models import Membership, User
from apps.bookings.models import Booking
from apps.fleet.services import document_bucket
from apps.notifications.models import Notification
from apps.notifications.services import company_admins, notify

from .models import DriverLeave, DriverProfile


@transaction.atomic
def create_driver(company, *, phone: str, full_name: str, created_by=None, **profile) -> DriverProfile:
    """Add a driver: find or create the person by phone, give them the driver role."""
    user, created = User.objects.get_or_create(phone=phone, defaults={"full_name": full_name})
    if not created and full_name and not user.full_name:
        user.full_name = full_name
        user.save(update_fields=["full_name"])
    membership = Membership.objects.filter(company=company, user=user).first()
    if membership and membership.role != Membership.Role.DRIVER:
        raise ValidationError({"phone": _("This person already works here as %(role)s.") % {"role": membership.get_role_display()}})
    if DriverProfile.objects.filter(company=company, user=user).exists():
        raise ValidationError({"phone": _("This driver is already registered.")})
    if membership is None:
        Membership.objects.create(company=company, user=user, role=Membership.Role.DRIVER)
    return DriverProfile.objects.create(company=company, user=user, **profile)


def _local_dates(start: datetime, end: datetime) -> tuple[date, date]:
    """Calendar days (Sri Lanka time) touched by [start, end)."""
    last = end - timedelta(microseconds=1)
    return timezone.localtime(start).date(), timezone.localtime(last).date()


def leaves_overlapping(company, driver, start: datetime, end: datetime):
    first, last = _local_dates(start, end)
    return DriverLeave.objects.for_company(company).filter(driver=driver, start_date__lte=last, end_date__gte=first)


def drivers_on_leave(company, start: datetime, end: datetime) -> set[int]:
    first, last = _local_dates(start, end)
    return set(
        DriverLeave.objects.for_company(company)
        .filter(start_date__lte=last, end_date__gte=first)
        .values_list("driver_id", flat=True)
    )


@transaction.atomic
def add_leave(company, *, driver, start_date: date, end_date: date, reason: str = "", created_by=None) -> DriverLeave:
    if end_date < start_date:
        raise ValidationError({"end_date": _("End date must be after start date.")})
    # Lock the driver's row so a trip can't be assigned while we check.
    User.objects.select_for_update().filter(pk=driver.pk).first()
    tz = timezone.get_current_timezone()
    start = datetime.combine(start_date, datetime.min.time(), tz)
    end = datetime.combine(end_date + timedelta(days=1), datetime.min.time(), tz)
    clash = Booking.objects.for_company(company).filter(
        driver=driver, blocks_vehicle=True, start_at__lt=end, end_at__gt=start
    ).order_by("start_at").first()
    if clash:
        raise ValidationError(
            {"start_date": _("There is a trip (%(ref)s) on these days. Reassign it first.") % {"ref": clash.reference}}
        )
    return DriverLeave.objects.create(
        company=company, driver=driver, start_date=start_date, end_date=end_date, reason=reason, created_by=created_by
    )


def licence_alerts(company, today: date | None = None) -> list[tuple[DriverProfile, int, str]]:
    today = today or timezone.localdate()
    result = []
    profiles = DriverProfile.objects.for_company(company).filter(
        licence_expires_on__isnull=False,
        user__memberships__company=company,
        user__memberships__role=Membership.Role.DRIVER,
        user__memberships__is_active=True,
    ).select_related("user")
    for p in profiles:
        days = p.licence_days_left(today)
        bucket = document_bucket(days)
        if bucket:
            result.append((p, days, bucket))
    return result


def send_licence_alerts(company, today: date | None = None) -> int:
    """Tell owners/managers and the driver about expiring or expired licences."""
    admins = list(company_admins(company))
    created = 0
    for profile, days, bucket in licence_alerts(company, today):
        name = profile.user.full_name or profile.user.phone

        def render(profile=profile, days=days, bucket=bucket, name=name):
            if bucket == "expired":
                return (
                    _("Driving licence expired: %(name)s") % {"name": name},
                    _("%(name)s's driving licence expired on %(date)s. Don't assign trips until it is renewed.")
                    % {"name": name, "date": profile.licence_expires_on},
                )
            return (
                _("Driving licence expires in %(days)s days: %(name)s") % {"days": days, "name": name},
                _("%(name)s's driving licence expires on %(date)s.") % {"name": name, "date": profile.licence_expires_on},
            )

        level = (
            Notification.Level.DANGER
            if bucket == "expired"
            else Notification.Level.WARNING
            if days <= 7
            else Notification.Level.INFO
        )
        common = dict(
            kind="licence_expired" if bucket == "expired" else "licence_expiring",
            level=level,
            render=render,
            data={"driver_id": profile.user_id, "days_left": days},
            dedupe_key=f"licence:{profile.pk}:{profile.licence_expires_on}:{bucket}",
        )
        created += len(notify(company, admins, link=f"/drivers/{profile.pk}", **common))
        created += len(notify(company, [profile.user], link="/profile", email=False, **common))
    return created
