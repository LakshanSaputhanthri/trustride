"""Platform admin dashboard (/super/): key figures, what needs attention, system status."""

import logging
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.db.models import Count, Sum
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

logger = logging.getLogger(__name__)


@dataclass
class Status:
    name: str
    state: str  # "success" | "warning" | "danger" (Unfold label variants)
    message: str


def money(cents) -> str:
    return f"LKR {(cents or 0) / 100:,.2f}"


def _check(name, fn):
    try:
        return fn()
    except Exception as exc:  # a broken service must not break the dashboard
        logger.warning("dashboard check %s failed: %s", name, exc)
        return Status(name, "danger", str(exc)[:200])


def _database():
    with connection.cursor() as cur:
        cur.execute("SELECT version()")
        version = cur.fetchone()[0].split(" on ")[0]
    return Status(_("Database"), "success", version)


def _cache():
    backend = settings.CACHES["default"]["BACKEND"].rsplit(".", 1)[-1]
    cache.set("dashboard:ping", "ok", 10)
    if cache.get("dashboard:ping") != "ok":
        return Status(_("Cache"), "danger", backend)
    if backend == "LocMemCache":
        return Status(_("Cache"), "warning", _("In-process memory; rate limits are per worker. Set CACHE_URL."))
    return Status(_("Cache"), "success", backend)


def _tasks():
    if settings.CELERY_TASK_ALWAYS_EAGER:
        return Status(_("Background tasks"), "warning", _("Run inline (CELERY_TASK_ALWAYS_EAGER); no scheduled jobs."))
    from config.celery import app

    with app.connection_for_read() as conn:
        try:
            conn.ensure_connection(max_retries=1, timeout=1)
        except Exception:
            return Status(_("Background tasks"), "danger", _("Cannot reach the task broker (REDIS_URL)."))
        replies = app.control.ping(timeout=1.0, connection=conn)
    if not replies:
        return Status(_("Background tasks"), "danger", _("No Celery worker answered."))
    return Status(_("Background tasks"), "success", _("%(n)d worker(s) online") % {"n": len(replies)})


def _sms():
    if settings.SMS_BACKEND == "console":
        return Status(_("SMS"), "warning", _("Console: codes are printed, no SMS is sent."))
    return Status(_("SMS"), "success", settings.SMS_BACKEND)


def _system_status():
    return [
        _check(_("Database"), _database),
        _check(_("Cache"), _cache),
        _check(_("Background tasks"), _tasks),
        _check(_("SMS"), _sms),
    ]


def dashboard_callback(request, context):
    from apps.billing.models import Invoice
    from apps.bookings.models import Booking
    from apps.companies.models import Company
    from apps.fleet.models import Vehicle

    today = timezone.localdate()
    month_start = today.replace(day=1)

    companies = dict(Company.objects.values_list("status").annotate(n=Count("id")))
    overdue = Invoice.objects.filter(status=Invoice.Status.ISSUED, due_date__lt=today).select_related("company")
    outstanding = Invoice.objects.filter(status=Invoice.Status.ISSUED).aggregate(t=Sum("total_cents"))["t"]
    paid_this_month = Invoice.objects.filter(
        status=Invoice.Status.PAID, paid_at__date__gte=month_start
    ).aggregate(t=Sum("total_cents"))["t"]

    context["kpis"] = [
        {
            "title": _("Companies"),
            "icon": "apartment",
            "value": sum(companies.values()),
            "footer": _("%(active)d active · %(trial)d trial · %(suspended)d suspended") % {
                "active": companies.get(Company.Status.ACTIVE, 0),
                "trial": companies.get(Company.Status.TRIAL, 0),
                "suspended": companies.get(Company.Status.SUSPENDED, 0),
            },
            "href": reverse("admin:companies_company_changelist"),
        },
        {
            "title": _("Bookings this month"),
            "icon": "event_available",
            "value": Booking.objects.filter(created_at__date__gte=month_start).exclude(
                status=Booking.Status.DRAFT
            ).count(),
            "footer": _("%(n)d on a trip right now") % {
                "n": Booking.objects.filter(status=Booking.Status.ONGOING).count()
            },
            "href": reverse("admin:bookings_booking_changelist"),
        },
        {
            "title": _("Vehicles"),
            "icon": "directions_car",
            "value": Vehicle.objects.count(),
            "footer": _("Across all companies"),
            "href": reverse("admin:fleet_vehicle_changelist"),
        },
        {
            "title": _("Platform billing"),
            "icon": "receipt_long",
            "value": money(paid_this_month),
            "footer": _("received this month · %(out)s outstanding") % {"out": money(outstanding)},
            "href": reverse("admin:billing_invoice_changelist"),
        },
    ]

    context["overdue_invoices"] = {
        "headers": [_("Invoice"), _("Company"), _("Due"), _("Amount")],
        "rows": [
            [inv.number or str(inv), inv.company.name, inv.due_date.isoformat(), money(inv.total_cents)]
            for inv in overdue.order_by("due_date")[:8]
        ],
    }
    context["overdue_count"] = overdue.count()

    context["new_companies"] = {
        "headers": [_("Company"), _("Subdomain"), _("Status"), _("Joined")],
        "rows": [
            [c.name, c.slug, c.get_status_display(), timezone.localtime(c.created_at).date().isoformat()]
            for c in Company.objects.order_by("-created_at")[:8]
        ],
    }

    context["system_status"] = _system_status()
    return context
