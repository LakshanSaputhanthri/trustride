"""Fleet: vehicles, partner owners and agreements, documents, services and odometer.

Money is stored as integer cents (LKR x 100) in fields ending in `_cents`.
Distances are whole kilometres.
"""

import re
from datetime import date, timedelta

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeBoundary, RangeOperators
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Func, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TenantScopedModel
from apps.core.uploads import private_upload, public_upload


def normalize_registration(value: str) -> str:
    """'wp  cab-1234' -> 'WP CAB-1234'"""
    return re.sub(r"\s+", " ", str(value)).strip().upper()


class PartnerOwner(TenantScopedModel):
    """Someone outside the company whose vehicle the company rents out for a share."""

    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    nic = models.CharField(_("NIC no."), max_length=20, blank=True)
    address = models.TextField(blank=True)
    bank_name = models.CharField(max_length=100, blank=True)
    bank_branch = models.CharField(max_length=100, blank=True)
    bank_account_name = models.CharField(max_length=150, blank=True)
    bank_account_no = models.CharField(max_length=40, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Vehicle(TenantScopedModel):
    class Category(models.TextChoices):
        CAR = "car", _("Car")
        SUV = "suv", _("SUV")
        VAN = "van", _("Van")
        MINIBUS = "minibus", _("Mini bus")
        BUS = "bus", _("Bus")
        PICKUP = "pickup", _("Pickup / cab")
        OTHER = "other", _("Other")

    class Transmission(models.TextChoices):
        AUTO = "auto", _("Automatic")
        MANUAL = "manual", _("Manual")

    class Fuel(models.TextChoices):
        PETROL = "petrol", _("Petrol")
        DIESEL = "diesel", _("Diesel")
        HYBRID = "hybrid", _("Hybrid")
        ELECTRIC = "electric", _("Electric")

    class Ownership(models.TextChoices):
        OWNED = "owned", _("Company owned")
        PARTNER = "partner", _("Partner owned")

    class DriverOption(models.TextChoices):
        SELF_DRIVE = "self_drive", _("Without driver only")
        OPTIONAL = "optional", _("With or without driver")
        REQUIRED = "required", _("With driver only")

    class Status(models.TextChoices):
        ACTIVE = "active", _("Active")
        MAINTENANCE = "maintenance", _("In maintenance")
        INACTIVE = "inactive", _("Inactive")

    registration_no = models.CharField(max_length=20, help_text=_("e.g. WP CAB-1234"))
    make = models.CharField(max_length=50, help_text=_("e.g. Toyota"))
    model = models.CharField(max_length=50, help_text=_("e.g. Axio"))
    year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1950), MaxValueValidator(2100)], null=True, blank=True
    )
    color = models.CharField(max_length=30, blank=True)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.CAR)
    transmission = models.CharField(
        max_length=10, choices=Transmission.choices, default=Transmission.AUTO
    )
    fuel_type = models.CharField(max_length=10, choices=Fuel.choices, default=Fuel.PETROL)
    seats = models.PositiveSmallIntegerField(default=4)
    has_ac = models.BooleanField(_("Air conditioned"), default=True)
    ownership = models.CharField(max_length=10, choices=Ownership.choices, default=Ownership.OWNED)

    # Pricing (each vehicle has its own)
    daily_rate_cents = models.PositiveBigIntegerField(
        _("Daily rate without driver"), default=0, help_text=_("Used when the customer drives.")
    )
    km_limit_per_day = models.PositiveIntegerField(
        null=True, blank=True, help_text=_("Free km per day. Empty = unlimited.")
    )
    extra_km_rate_cents = models.PositiveBigIntegerField(default=0)
    driver_option = models.CharField(
        max_length=12, choices=DriverOption.choices, default=DriverOption.OPTIONAL
    )
    daily_rate_with_driver_cents = models.PositiveBigIntegerField(
        _("Daily rate with driver"), default=0, help_text=_("The full price per day, driver included.")
    )
    deposit_cents = models.PositiveBigIntegerField(
        default=0, help_text=_("Refundable security deposit")
    )

    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    current_odometer_km = models.PositiveIntegerField(default=0)
    service_interval_km = models.PositiveIntegerField(default=5000)
    service_interval_days = models.PositiveIntegerField(default=180)

    description_en = models.TextField(blank=True)
    description_si = models.TextField(blank=True)
    show_on_website = models.BooleanField(default=True)

    class Meta:
        ordering = ["registration_no"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "registration_no"], name="uniq_vehicle_company_registration"
            ),
        ]

    def __str__(self):
        return f"{self.registration_no} ({self.make} {self.model})"

    def daily_rate_for(self, with_driver: bool) -> int:
        return self.daily_rate_with_driver_cents if with_driver else self.daily_rate_cents

    def rate_errors(self) -> dict:
        """Each way the vehicle is offered needs its own daily rate."""
        errors = {}
        if self.driver_option != self.DriverOption.REQUIRED and not self.daily_rate_cents:
            errors["daily_rate_cents"] = _("Enter the daily rate without a driver.")
        if self.driver_option != self.DriverOption.SELF_DRIVE and not self.daily_rate_with_driver_cents:
            errors["daily_rate_with_driver_cents"] = _("Enter the daily rate with a driver.")
        return errors

    def clean(self):
        super().clean()
        if errors := self.rate_errors():
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.registration_no = normalize_registration(self.registration_no)
        super().save(*args, **kwargs)

    # --- Partner agreement ---
    def agreement_on(self, day: date | None = None):
        day = day or timezone.localdate()
        return (
            self.agreements.filter(start_date__lte=day)
            .filter(Q(end_date__isnull=True) | Q(end_date__gte=day))
            .select_related("owner")
            .first()
        )

    # --- Documents ---
    def current_documents(self) -> dict[str, "VehicleDocument"]:
        """Latest document of each type (by expiry date, then upload time)."""
        latest = {}
        order = ("doc_type", models.F("expires_on").desc(nulls_last=True), "-created_at")
        for doc in self.documents.order_by(*order):
            latest.setdefault(doc.doc_type, doc)
        return latest

    def compliance_problems(self, until: date | None = None) -> list[str]:
        """Document types that are missing or expire before `until` (default today).

        Bookings will be refused for a vehicle with problems over the rental period.
        """
        until = until or timezone.localdate()
        current = self.current_documents()
        problems = []
        for doc_type in VehicleDocument.REQUIRED_FOR_RENTAL:
            doc = current.get(doc_type)
            if doc is None:
                problems.append(f"{doc_type}:missing")
            elif doc.expires_on is not None and doc.expires_on < until:
                problems.append(f"{doc_type}:expired")
        return problems

    # --- Service ---
    def last_service(self):
        return self.services.order_by("-service_date", "-odometer_km", "-created_at").first()

    def service_due(self) -> dict:
        """When the next service is due and whether it is overdue / due soon."""
        last = self.last_service()
        if last is None:
            return {"status": "unknown", "next_km": None, "next_date": None, "last_service_id": None}
        next_km, next_date = last.next_service_km, last.next_service_date
        today = timezone.localdate()
        km_left = None if next_km is None else next_km - self.current_odometer_km
        days_left = None if next_date is None else (next_date - today).days
        if (km_left is not None and km_left <= 0) or (days_left is not None and days_left <= 0):
            status = "overdue"
        elif (km_left is not None and km_left <= settings.SERVICE_DUE_SOON_KM) or (
            days_left is not None and days_left <= settings.SERVICE_DUE_SOON_DAYS
        ):
            status = "due_soon"
        else:
            status = "ok"
        return {
            "status": status,
            "next_km": next_km,
            "next_date": next_date,
            "km_left": km_left,
            "days_left": days_left,
            "last_service_id": last.pk,
        }


MAX_VEHICLE_PHOTOS = 5


class VehiclePhoto(TenantScopedModel):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to=public_upload("vehicles"))
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]


class DateRange(Func):
    function = "DATERANGE"
    output_field = DateRangeField()


class PartnerAgreement(TenantScopedModel):
    """Terms under which a partner's vehicle is rented out. Agreements for one vehicle
    may not overlap in time (enforced by the database)."""

    class PayoutType(models.TextChoices):
        PERCENT = "percent", _("Percentage of each hire")
        FIXED_PER_HIRE = "fixed_per_hire", _("Fixed amount per hire")
        FIXED_MONTHLY = "fixed_monthly", _("Fixed monthly amount")

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="agreements")
    owner = models.ForeignKey(PartnerOwner, on_delete=models.PROTECT, related_name="agreements")
    payout_type = models.CharField(max_length=15, choices=PayoutType.choices)
    owner_percent = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True, help_text=_("Owner's share, e.g. 70.00")
    )
    monthly_amount_cents = models.PositiveBigIntegerField(null=True, blank=True)
    hire_amount_cents = models.PositiveBigIntegerField(
        null=True, blank=True, help_text=_("Paid to the owner for each finished hire")
    )
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True, help_text=_("Empty = no end date"))
    document = models.FileField(upload_to=private_upload("agreements"), blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__isnull=True) | Q(end_date__gte=models.F("start_date")),
                name="agreement_end_after_start",
            ),
            models.CheckConstraint(
                condition=(
                    Q(payout_type="percent", owner_percent__gt=0, owner_percent__lte=100)
                    | Q(payout_type="fixed_monthly", monthly_amount_cents__isnull=False)
                    | Q(payout_type="fixed_per_hire", hire_amount_cents__isnull=False)
                ),
                name="agreement_payout_terms",
            ),
            ExclusionConstraint(
                name="agreement_no_overlap",
                expressions=[
                    ("vehicle", RangeOperators.EQUAL),
                    (
                        DateRange("start_date", "end_date", RangeBoundary(inclusive_upper=True)),
                        RangeOperators.OVERLAPS,
                    ),
                ],
            ),
        ]

    def __str__(self):
        return f"{self.vehicle} – {self.owner}"


class VehicleDocument(TenantScopedModel):
    class DocType(models.TextChoices):
        REVENUE_LICENCE = "revenue_licence", _("Revenue licence")
        INSURANCE = "insurance", _("Insurance")
        EMISSION_TEST = "emission_test", _("Emission test")
        REGISTRATION = "registration", _("Registration certificate (CR)")
        FITNESS = "fitness", _("Fitness certificate")
        LEASE = "lease", _("Lease / finance agreement")
        OTHER = "other", _("Other")

    # These must be valid for a vehicle to be rented.
    REQUIRED_FOR_RENTAL = (DocType.INSURANCE, DocType.REVENUE_LICENCE)
    # These need an expiry date.
    EXPIRING_TYPES = (
        DocType.REVENUE_LICENCE,
        DocType.INSURANCE,
        DocType.EMISSION_TEST,
        DocType.FITNESS,
    )

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(max_length=20, choices=DocType.choices)
    reference_no = models.CharField(_("Policy / licence no."), max_length=60, blank=True)
    provider = models.CharField(
        max_length=100, blank=True, help_text=_("Insurer, testing centre, etc.")
    )
    issued_on = models.DateField(null=True, blank=True)
    expires_on = models.DateField(null=True, blank=True)
    file = models.FileField(upload_to=private_upload("documents"), blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["vehicle", "doc_type", "-expires_on"]
        indexes = [models.Index(fields=["company", "expires_on"])]
        constraints = [
            models.CheckConstraint(
                condition=~Q(
                    doc_type__in=["revenue_licence", "insurance", "emission_test", "fitness"]
                )
                | Q(expires_on__isnull=False),
                name="document_expiry_required",
            ),
        ]

    def __str__(self):
        return f"{self.vehicle.registration_no} – {self.get_doc_type_display()}"

    def days_left(self, today: date | None = None) -> int | None:
        if self.expires_on is None:
            return None
        return (self.expires_on - (today or timezone.localdate())).days

    def status(self, today: date | None = None) -> str:
        days = self.days_left(today)
        if days is None:
            return "valid"
        if days < 0:
            return "expired"
        if days <= max(settings.DOCUMENT_ALERT_DAYS):
            return "expiring"
        return "valid"


class ServiceRecord(TenantScopedModel):
    class ServiceType(models.TextChoices):
        REGULAR = "regular", _("Regular service")
        REPAIR = "repair", _("Repair")
        TYRES = "tyres", _("Tyres")
        BATTERY = "battery", _("Battery")
        ACCIDENT = "accident", _("Accident repair")
        OTHER = "other", _("Other")

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="services")
    service_type = models.CharField(
        max_length=10, choices=ServiceType.choices, default=ServiceType.REGULAR
    )
    service_date = models.DateField()
    odometer_km = models.PositiveIntegerField()
    description = models.TextField(blank=True)
    garage = models.CharField(max_length=100, blank=True)
    cost_cents = models.PositiveBigIntegerField(default=0)
    invoice = models.FileField(upload_to=private_upload("service-invoices"), blank=True)
    next_service_km = models.PositiveIntegerField(null=True, blank=True)
    next_service_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-service_date", "-odometer_km"]

    def __str__(self):
        return f"{self.vehicle.registration_no} – {self.get_service_type_display()} {self.service_date}"

    def fill_next_service_defaults(self):
        """Regular services set the next due point from the vehicle's intervals."""
        if self.service_type != self.ServiceType.REGULAR:
            return
        if self.next_service_km is None:
            self.next_service_km = self.odometer_km + self.vehicle.service_interval_km
        if self.next_service_date is None:
            self.next_service_date = self.service_date + timedelta(
                days=self.vehicle.service_interval_days
            )


class OdometerReading(TenantScopedModel):
    """Every odometer reading, so mileage history is auditable. Trips (step 3) add
    start/end readings; services add one automatically."""

    class Source(models.TextChoices):
        MANUAL = "manual", _("Manual entry")
        SERVICE = "service", _("Service")
        TRIP_START = "trip_start", _("Trip start")
        TRIP_END = "trip_end", _("Trip end")
        CORRECTION = "correction", _("Correction")

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="odometer_readings")
    reading_km = models.PositiveIntegerField()
    recorded_at = models.DateTimeField(default=timezone.now)
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.MANUAL)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    photo = models.ImageField(upload_to=private_upload("odometer"), blank=True)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-recorded_at", "-id"]

    def __str__(self):
        return f"{self.vehicle.registration_no}: {self.reading_km} km"
