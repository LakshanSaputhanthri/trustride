"""Look of the platform admin (/super/), built on django-unfold."""

from django.conf import settings
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


def environment_callback(request):
    if settings.DEBUG:
        return _("Development"), "danger"
    return _("Production"), "success"


def changelist(app_label: str, model_name: str):
    return reverse_lazy(f"admin:{app_label}_{model_name.lower()}_changelist")


def overdue_invoices_badge(request):
    from apps.billing.models import Invoice

    count = Invoice.objects.filter(status=Invoice.Status.ISSUED, due_date__lt=timezone.localdate()).count()
    return count or None


def suspended_companies_badge(request):
    from apps.companies.models import Company

    return Company.objects.filter(status=Company.Status.SUSPENDED).count() or None


def item(title, icon, app_label, model_name, **extra):
    return {"title": title, "icon": icon, "link": changelist(app_label, model_name), **extra}


UNFOLD_ADMIN_UI = {
    "SITE_TITLE": "TrustRide Platform",
    "SITE_HEADER": "TrustRide",
    "SITE_SUBHEADER": _("Rent-a-car platform admin"),
    "SITE_SYMBOL": "directions_car",
    "BORDER_RADIUS": "10px",
    "ENVIRONMENT": "config.admin.environment_callback",
    "DASHBOARD_CALLBACK": "apps.core.dashboard.dashboard_callback",
    "COLORS": {
        # Blue, generated like FitConnect's palette (uicolors.app) from #2563eb
        "primary": {
            "50": "#eff6ff",
            "100": "#dbeafe",
            "200": "#bfdbfe",
            "300": "#93c5fd",
            "400": "#60a5fa",
            "500": "#3b82f6",
            "600": "#2563eb",
            "700": "#1d4ed8",
            "800": "#1e40af",
            "900": "#1e3a8a",
            "950": "#172554",
        },
    },
    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": True,
        # Icon names: https://fonts.google.com/icons
        "navigation": [
            {
                "title": _("Overview"),
                "items": [
                    {"title": _("Dashboard"), "icon": "dashboard", "link": reverse_lazy("admin:index")},
                ],
            },
            {
                "title": _("Companies"),
                "collapsible": True,
                "items": [
                    item(_("Companies"), "apartment", "companies", "Company",
                         badge="config.admin.suspended_companies_badge"),
                    item(_("Website settings"), "web", "company_sites", "SiteSettings"),
                    item(_("Website highlights"), "star", "company_sites", "SiteHighlight"),
                    item(_("Website FAQs"), "help", "company_sites", "SiteFaq"),
                ],
            },
            {
                "title": _("People"),
                "collapsible": True,
                "items": [
                    item(_("Users"), "person", "accounts", "User"),
                    item(_("Memberships"), "badge", "accounts", "Membership"),
                    item(_("Customers"), "groups", "accounts", "Customer"),
                    item(_("Drivers"), "id_card", "drivers", "DriverProfile"),
                    item(_("Driver leave"), "event_busy", "drivers", "DriverLeave"),
                    item(_("Login codes"), "password", "accounts", "PhoneOTP"),
                    item(_("Permission groups"), "security", "auth", "Group"),
                ],
            },
            {
                "title": _("Fleet"),
                "collapsible": True,
                "items": [
                    item(_("Vehicles"), "directions_car", "fleet", "Vehicle"),
                    item(_("Vehicle documents"), "description", "fleet", "VehicleDocument"),
                    item(_("Service records"), "build", "fleet", "ServiceRecord"),
                    item(_("Odometer readings"), "speed", "fleet", "OdometerReading"),
                    item(_("Partner owners"), "handshake", "fleet", "PartnerOwner"),
                    item(_("Partner agreements"), "contract", "fleet", "PartnerAgreement"),
                ],
            },
            {
                "title": _("Bookings & payments"),
                "collapsible": True,
                "items": [
                    item(_("Bookings"), "event_available", "bookings", "Booking"),
                    item(_("Booking settings"), "tune", "bookings", "BookingSettings"),
                    item(_("Payments"), "payments", "payments", "Payment"),
                    item(_("Reviews"), "reviews", "feedback", "Review"),
                ],
            },
            {
                "title": _("Payroll"),
                "collapsible": True,
                "items": [
                    item(_("Payroll runs"), "request_quote", "payroll", "PayrollRun"),
                    item(_("Pay details"), "account_balance_wallet", "payroll", "PayProfile"),
                    item(_("Payroll settings"), "settings", "payroll", "PayrollSettings"),
                ],
            },
            {
                "title": _("Platform billing"),
                "collapsible": True,
                "items": [
                    item(_("Invoices"), "receipt_long", "billing", "Invoice",
                         badge="config.admin.overdue_invoices_badge"),
                    item(_("Subscriptions"), "card_membership", "billing", "Subscription"),
                    item(_("Plans"), "sell", "billing", "Plan"),
                    item(_("Platform settings"), "settings", "billing", "PlatformSettings"),
                ],
            },
            {
                "title": _("System"),
                "collapsible": True,
                "items": [
                    item(_("Notifications"), "notifications", "notifications", "Notification"),
                ],
            },
        ],
    },
}
