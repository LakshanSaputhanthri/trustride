from dataclasses import dataclass
from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.notifications.models import Notification
from apps.notifications.services import company_admins, notify

from .models import OdometerReading, ServiceRecord, Vehicle, VehicleDocument

# Sources that may record a reading lower than the vehicle's current odometer:
# a service entered after the fact, or a deliberate correction.
_MAY_BE_LOWER = {OdometerReading.Source.SERVICE, OdometerReading.Source.CORRECTION}


def record_odometer(
    vehicle: Vehicle,
    reading_km: int,
    *,
    source: str = OdometerReading.Source.MANUAL,
    user=None,
    note: str = "",
    recorded_at=None,
    photo=None,
) -> OdometerReading:
    """Save a reading and move the vehicle's current odometer forward.

    A correction sets the odometer to exactly the given value. Any other reading
    lower than the current odometer is refused, except late-entered services.
    """
    with transaction.atomic():
        v = Vehicle.objects.select_for_update().get(pk=vehicle.pk)
        if reading_km < v.current_odometer_km and source not in _MAY_BE_LOWER:
            raise ValidationError(
                {
                    "reading_km": _(
                        "Reading %(new)s km is lower than the current odometer %(current)s km."
                    )
                    % {"new": reading_km, "current": v.current_odometer_km}
                }
            )
        reading = OdometerReading.objects.create(
            company=v.company,
            vehicle=v,
            reading_km=reading_km,
            source=source,
            recorded_by=user,
            note=note,
            recorded_at=recorded_at or timezone.now(),
            photo=photo or "",
        )
        if source == OdometerReading.Source.CORRECTION or reading_km > v.current_odometer_km:
            v.current_odometer_km = reading_km
            v.save(update_fields=["current_odometer_km", "updated_at"])
        vehicle.current_odometer_km = v.current_odometer_km
    return reading


def save_service_record(record: ServiceRecord, user=None) -> ServiceRecord:
    """Save a service (new or edited), fill next-due defaults and log its odometer reading."""
    is_new = record.pk is None
    record.fill_next_service_defaults()
    with transaction.atomic():
        record.save()
        if is_new:
            record_odometer(
                record.vehicle,
                record.odometer_km,
                source=OdometerReading.Source.SERVICE,
                user=user,
                note=f"service #{record.pk}",
            )
    return record


# --- Alerts -------------------------------------------------------------------


@dataclass
class DocumentAlert:
    document: VehicleDocument
    days_left: int
    bucket: str  # "30", "14", "7", "1" or "expired"


def document_bucket(days_left: int) -> str | None:
    """Which alert bucket a document is in. Each bucket alerts once, so a missed daily
    run still sends the alert the next day."""
    if days_left < 0:
        return "expired"
    for threshold in sorted(settings.DOCUMENT_ALERT_DAYS):
        if days_left <= threshold:
            return str(threshold)
    return None


def active_vehicles(company):
    return Vehicle.objects.for_company(company).exclude(status=Vehicle.Status.INACTIVE)


def document_alerts(company, today: date | None = None) -> list[DocumentAlert]:
    """Current documents (latest of each type per vehicle) that are expiring or expired."""
    today = today or timezone.localdate()
    alerts = []
    for vehicle in active_vehicles(company).prefetch_related("documents"):
        latest: dict[str, VehicleDocument] = {}
        docs = sorted(
            vehicle.documents.all(),
            key=lambda d: (d.expires_on or date.max, d.created_at),
            reverse=True,
        )
        for doc in docs:
            latest.setdefault(doc.doc_type, doc)
        for doc in latest.values():
            if doc.expires_on is None:
                continue
            days = doc.days_left(today)
            bucket = document_bucket(days)
            if bucket:
                doc.vehicle = vehicle
                alerts.append(DocumentAlert(doc, days, bucket))
    alerts.sort(key=lambda a: a.days_left)
    return alerts


def service_alerts(company) -> list[tuple[Vehicle, dict]]:
    result = []
    for vehicle in active_vehicles(company):
        due = vehicle.service_due()
        if due["status"] in ("overdue", "due_soon"):
            result.append((vehicle, due))
    return result


def send_company_fleet_alerts(company, today: date | None = None) -> int:
    """Notify the company's owners and managers. Safe to run repeatedly. Returns the
    number of notifications created."""
    recipients = list(company_admins(company))
    if not recipients:
        return 0
    created = 0

    for alert in document_alerts(company, today):
        doc = alert.document
        reg = doc.vehicle.registration_no

        def render(doc=doc, reg=reg, alert=alert):
            doc_name = doc.get_doc_type_display()
            if alert.bucket == "expired":
                title = _("%(doc)s expired: %(reg)s") % {"doc": doc_name, "reg": reg}
                body = _(
                    "The %(doc)s for %(reg)s expired on %(date)s. The vehicle cannot be "
                    "rented until it is renewed."
                ) % {"doc": doc_name, "reg": reg, "date": doc.expires_on}
            else:
                title = _("%(doc)s expires in %(days)s days: %(reg)s") % {
                    "doc": doc_name,
                    "days": alert.days_left,
                    "reg": reg,
                }
                body = _("The %(doc)s for %(reg)s expires on %(date)s.") % {
                    "doc": doc_name,
                    "reg": reg,
                    "date": doc.expires_on,
                }
            return title, body

        if alert.bucket == "expired":
            level = Notification.Level.DANGER
        elif alert.days_left <= 7:
            level = Notification.Level.WARNING
        else:
            level = Notification.Level.INFO
        created += len(
            notify(
                company,
                recipients,
                kind="document_expired" if alert.bucket == "expired" else "document_expiring",
                level=level,
                render=render,
                link=f"/fleet/vehicles/{doc.vehicle_id}",
                data={"vehicle_id": doc.vehicle_id, "document_id": doc.pk, "days_left": alert.days_left},
                dedupe_key=f"doc:{doc.pk}:{alert.bucket}",
            )
        )

    for vehicle, due in service_alerts(company):

        def render(vehicle=vehicle, due=due):
            reg = vehicle.registration_no
            if due["status"] == "overdue":
                title = _("Service overdue: %(reg)s") % {"reg": reg}
            else:
                title = _("Service due soon: %(reg)s") % {"reg": reg}
            body = _("Next service for %(reg)s is due at %(km)s km or on %(date)s.") % {
                "reg": reg,
                "km": due["next_km"] if due["next_km"] is not None else "-",
                "date": due["next_date"] or "-",
            }
            return title, body

        created += len(
            notify(
                company,
                recipients,
                kind="service_" + due["status"],
                level=Notification.Level.WARNING
                if due["status"] == "overdue"
                else Notification.Level.INFO,
                render=render,
                link=f"/fleet/vehicles/{vehicle.pk}",
                data={"vehicle_id": vehicle.pk, **{k: str(v) for k, v in due.items()}},
                dedupe_key=f"service:{due['last_service_id']}:{due['status']}",
            )
        )
    return created
