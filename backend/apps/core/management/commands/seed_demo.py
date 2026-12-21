"""Local testing: fill a company with realistic sample data.

    python manage.py seed_demo                    # new company "Ceylon Drive Rentals" (slug demo)
    python manage.py seed_demo --company j-k      # add sample data to an existing company
    python manage.py seed_demo --company j-k --reset   # remove that sample data and seed again
    python manage.py seed_demo --company j-k --remove  # only remove the sample data

Only runs with DEBUG=true. In an existing company, records that were already there are
never changed or deleted: only the sample records (marked by their phone numbers,
registration numbers and partner names) are removed by --reset. Sample staff and
drivers log in with DEMO_PASSWORD and the emails printed at the end.
"""

import io
import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q as models_q
from django.utils import timezone

from apps.accounts.models import Customer, Membership, User
from apps.billing.models import Plan, Subscription
from apps.bookings import services as booking_services
from apps.bookings.models import Booking, BookingSettings
from apps.companies.models import Company
from apps.drivers.models import DriverProfile
from apps.feedback.models import Review
from apps.fleet.models import (
    PartnerAgreement,
    PartnerOwner,
    ServiceRecord,
    Vehicle,
    VehicleDocument,
    VehiclePhoto,
)
from apps.payments.models import Payment
from apps.payroll import services as payroll_services
from apps.payroll.models import Attendance, PayProfile
from apps.sites.models import SiteSettings

DEMO_SLUG = "demo"
EMAIL_DOMAIN = "trustride.test"
HISTORY_DAYS = 180
FUTURE_DAYS = 35

S = Booking.Status
P = Payment

STAFF = [
    ("owner", "Nuwan Perera", "owner"),
    ("manager", "Dilani Fernando", "manager"),
    ("staff", "Kasun Silva", "staff"),
]
DRIVERS = [
    ("driver1", "Sunil Jayasinghe", "B1, B, D1"),
    ("driver2", "Ruwan Bandara", "B1, B, D1, D"),
    ("driver3", "Chaminda Rathnayake", "B1, B"),
]
CUSTOMERS = [
    "Amaya Wickramasinghe", "Tharindu Gunawardena", "Ishara Senanayake", "Pradeep Kumara",
    "Nadeesha Herath", "Lahiru Dissanayake", "Sachini Abeysekara", "Mohamed Rizwan",
    "Priya Ramanathan", "Oliver Bennett", "Hannah Müller", "Kavindu Liyanage",
]
REVIEWS = [
    (5, "Clean car and on time. Will rent again."),
    (5, "Very smooth process, friendly staff."),
    (4, "Good vehicle, pickup took a little longer than expected."),
    (5, "Driver was excellent and knew the roads well."),
    (4, "Fair price for the quality."),
    (3, "Car was fine but the AC was weak."),
    (5, "Best rental in Colombo so far."),
]
# make, model, year, colour, category, transmission, fuel, seats, driver option,
# self-drive rate, with-driver rate (Rs), km/day, extra km (Rs), deposit (Rs), RGB
VEHICLES = [
    ("Toyota", "Axio", 2017, "White", "car", "auto", "hybrid", 4, "optional", 8000, 11500, 150, 40, 25000, (59, 130, 246)),
    ("Toyota", "Prius", 2016, "Silver", "car", "auto", "hybrid", 4, "optional", 8500, 12000, 150, 45, 25000, (100, 116, 139)),
    ("Suzuki", "Wagon R", 2019, "Red", "car", "auto", "petrol", 4, "self_drive", 5500, 0, 120, 30, 15000, (220, 38, 38)),
    ("Honda", "Vezel", 2018, "Black", "suv", "auto", "hybrid", 4, "optional", 11000, 14500, 150, 50, 40000, (30, 41, 59)),
    ("Toyota", "Premio", 2018, "Pearl white", "car", "auto", "petrol", 4, "optional", 10000, 13500, 150, 45, 30000, (148, 163, 184)),
    ("Toyota", "KDH HiAce", 2015, "White", "van", "manual", "diesel", 14, "required", 0, 18000, 200, 60, 0, (16, 185, 129)),
    ("Nissan", "Caravan", 2014, "Silver", "van", "manual", "diesel", 12, "required", 0, 16500, 200, 55, 0, (234, 179, 8)),
    ("Mitsubishi", "Montero", 2013, "Grey", "suv", "auto", "diesel", 7, "optional", 16000, 20000, 150, 70, 60000, (71, 85, 105)),
]
PARTNERS = [
    ("Mahesh Karunaratne", "Commercial Bank", "Nugegoda", "8001234567"),
    ("Shirani de Mel", "Sampath Bank", "Kandy", "1029384756"),
]


def cents(rupees) -> int:
    return int(round(rupees * 100))


def photo_bytes(label: str, rgb: tuple[int, int, int], shade: float) -> bytes:
    """A simple drawn car on a coloured background (no real photos needed)."""
    from PIL import Image, ImageDraw

    w, h = 1200, 800
    bg = tuple(int(c * shade + 255 * (1 - shade) * 0.25) for c in rgb)
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 600, w, h], fill=(55, 65, 81))
    d.rounded_rectangle([220, 360, 980, 560], radius=60, fill=(248, 250, 252))
    d.rounded_rectangle([380, 250, 820, 400], radius=50, fill=(241, 245, 249))
    d.rectangle([420, 280, 590, 370], fill=(148, 163, 184))
    d.rectangle([610, 280, 780, 370], fill=(148, 163, 184))
    for x in (360, 840):
        d.ellipse([x - 70, 500, x + 70, 640], fill=(17, 24, 39))
        d.ellipse([x - 30, 540, x + 30, 600], fill=(156, 163, 175))
    d.text((60, 60), label, fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


class Command(BaseCommand):
    help = "Local testing: create a demo company with vehicles, bookings, staff and payroll (DEBUG only)."

    def add_arguments(self, parser):
        parser.add_argument("--company", default=DEMO_SLUG, help="Slug of the company to fill (default: a new demo company).")
        parser.add_argument("--reset", action="store_true", help="Remove earlier sample data first and seed again.")
        parser.add_argument("--remove", action="store_true", help="Only remove the sample data.")

    def handle(self, *args, company=DEMO_SLUG, reset=False, remove=False, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo only runs with DEBUG=true.")
        self.slug = company
        existing = Company.objects.filter(slug=company).first()
        if existing is None and company != DEMO_SLUG:
            raise CommandError(f"No company with slug '{company}'.")
        # Sample users' phones: +947700 + 2 digits for the company + 3 digits.
        self.phone_prefix = f"+947700{(existing.pk if existing else 0) % 100:02d}"
        self.email_tag = company.replace("-", "")
        if remove:
            if existing and self.has_sample_data(existing):
                self.remove_sample_data(existing)
            else:
                self.stdout.write("No sample data to remove.")
            return
        if existing and self.has_sample_data(existing):
            if not reset:
                raise CommandError(f"'{existing.name}' already has sample data. Use --reset to replace it.")
            self.remove_sample_data(existing)
            if existing.slug == DEMO_SLUG:
                existing = None  # the demo company itself was deleted
        self.rng = random.Random(42)
        self.password = settings.DEMO_PASSWORD
        with transaction.atomic():
            self.seed(existing)
        self.report()

    # --- Reset -----------------------------------------------------------------

    def sample_users(self, company):
        return User.objects.filter(phone__startswith=self.phone_prefix, is_staff=False)

    def sample_vehicles(self, company):
        regs = [self.registration(i, row) for i, row in enumerate(VEHICLES)]
        return Vehicle.objects.filter(company=company, registration_no__in=regs)

    def has_sample_data(self, company):
        return self.sample_users(company).exists() or self.sample_vehicles(company).exists()

    def remove_sample_data(self, company):
        from apps.payroll.models import PayrollRun

        users = self.sample_users(company)
        vehicles = self.sample_vehicles(company)
        with transaction.atomic():
            bookings = Booking.objects.filter(company=company).filter(
                models_q(vehicle__in=vehicles) | models_q(customer__user__in=users) | models_q(driver__in=users)
            )
            Payment.objects.filter(booking__in=bookings).delete()
            bookings.delete()
            PayrollRun.objects.filter(company=company, created_by__in=users).delete()
            for p in VehiclePhoto.objects.filter(vehicle__in=vehicles):
                p.image.delete(save=False)
            PartnerAgreement.objects.filter(vehicle__in=vehicles).delete()
            vehicles.delete()
            PartnerOwner.objects.filter(company=company, name__in=[p[0] for p in PARTNERS]).exclude(agreements__isnull=False).delete()
            if company.slug == DEMO_SLUG:
                company.delete()
            users.delete()
        self.stdout.write(f"Removed earlier sample data from '{company.name}'.")

    # --- Seed ------------------------------------------------------------------

    def seed(self, existing):
        today = timezone.localdate()
        self.now = timezone.now()
        if existing:
            c = self.company = existing
            self.bs = BookingSettings.for_company(c)
        else:
            c = self.company = self.new_company(today)
            self.phone_prefix = f"+947700{c.pk % 100:02d}"
        self.fill_people(today)

    def new_company(self, today):
        c = Company.objects.create(
            name="Ceylon Drive Rentals",
            slug=DEMO_SLUG,
            status=Company.Status.ACTIVE,
            phone="+94112345678",
            email=f"hello@{DEMO_SLUG}.{EMAIL_DOMAIN}",
            address="No. 25, Galle Road, Colombo 03",
            business_registration_no="PV 00123456",
        )
        plan = Plan.objects.filter(is_active=True).first() or Plan.objects.create(
            name="Standard", monthly_fee_cents=cents(5000), included_vehicles=5, per_vehicle_cents=cents(750),
        )
        Subscription.objects.create(company=c, plan=plan, starts_on=today - timedelta(days=HISTORY_DAYS))
        bs = self.bs = BookingSettings.for_company(c)
        bs.bank_transfer_details = "Ceylon Drive Rentals (Pvt) Ltd\nCommercial Bank, Kollupitiya\nA/C 1000 2233 44"
        bs.save()
        SiteSettings.objects.update_or_create(
            company=c,
            defaults=dict(
                hero_title_en="Explore Sri Lanka at your own pace",
                hero_title_si="ඔබේ වේගයෙන් ශ්‍රී ලංකාව දකින්න",
                hero_subtitle_en="Cars, SUVs and vans, with or without a driver. Airport pickup available.",
                hero_subtitle_si="රියදුරු සමඟ හෝ නැතිව කාර්, SUV සහ වෑන්. ගුවන් තොටුපළ ලබාගැනීම ඇත.",
                about_en="A family-run rental company in Colombo since 2012. Every vehicle is serviced on time and fully insured.",
                about_si="2012 සිට කොළඹ පවුලේ ව්‍යාපාරයක්. සෑම වාහනයක්ම නියමිත වේලාවට සේවා කර පූර්ණ රක්ෂණය කර ඇත.",
                opening_hours_en="Every day, 7:00 am – 9:00 pm",
                opening_hours_si="සෑම දිනකම, පෙ.ව. 7:00 – ප.ව. 9:00",
                whatsapp="+94771234567",
            ),
        )
        return c

    def fill_people(self, today):
        c = self.company
        n = iter(range(1, 1000))
        self.users = {}
        real_owner = (
            Membership.objects.filter(company=c, role=Membership.Role.OWNER, is_active=True)
            .exclude(user__phone__startswith=self.phone_prefix).select_related("user").first()
        )
        for key, name, role in STAFF:
            i = next(n)
            if role == "owner" and real_owner:
                self.users[key] = real_owner.user  # keep the company's real owner; add no sample owner
                continue
            u = self.user(i, key, name)
            Membership.objects.create(company=c, user=u, role=role)
            self.users[key] = u
        self.drivers = []
        for key, name, classes in DRIVERS:
            u = self.user(next(n), key, name)
            Membership.objects.create(company=c, user=u, role=Membership.Role.DRIVER)
            DriverProfile.objects.create(
                company=c, user=u, licence_classes=classes, licence_no=f"B{self.rng.randint(1000000, 9999999)}",
                licence_expires_on=today + timedelta(days=self.rng.randint(200, 1500)),
                nic_no=f"{self.rng.randint(196500000, 199999999)}V", joined_on=today - timedelta(days=700),
                emergency_contact_name="Family", emergency_contact_phone="+94770000999",
            )
            self.users[key] = u
            self.drivers.append(u)
        self.owner = self.users["owner"]

        self.pay_profiles(today)
        self.attendance(today)
        partners = self.partners()
        self.vehicles = self.fleet(today, partners)
        self.customers = [self.customer(next(n), name) for name in CUSTOMERS]
        self.bookings()
        self.payroll(today)

    def user(self, i, key, name):
        return User.objects.create_user(
            phone=f"{self.phone_prefix}{i:03d}", password=self.password, full_name=name,
            email=self.email(key),
        )

    def email(self, key):
        return f"{key}.{self.email_tag}@{EMAIL_DOMAIN}"

    @staticmethod
    def registration(i, row):
        cat = row[4]
        return f"WP {'CA' if cat == 'car' else 'P' + 'ABCDEFGH'[i]}{'BCDEFGHJ'[i]}-{4100 + i * 137}"

    def customer(self, i, name):
        u = User.objects.create_user(phone=f"{self.phone_prefix}{100 + i:03d}", full_name=name)
        first = name.split()[0].lower()
        return Customer.objects.create(
            company=self.company, user=u, full_name=name, email=f"{first}@example.com",
            nic_or_passport=f"{self.rng.randint(198000000, 200299999)}V",
            driving_licence_no=f"B{self.rng.randint(1000000, 9999999)}", address="Colombo",
        )

    def pay_profiles(self, today):
        c = self.company
        rows = [
            ("manager", "Operations manager", 120000, 0, 0, True),
            ("staff", "Booking officer", 65000, 0, 0, True),
            ("driver1", "Driver", 45000, 1500, 1000, True),
            ("driver2", "Driver", 45000, 1500, 1000, True),
            ("driver3", "Driver (freelance)", 0, 2500, 2000, False),
        ]
        for key, title, basic, trip, day, epf in rows:
            PayProfile.objects.create(
                company=c, user=self.users[key], designation=title, basic_salary_cents=cents(basic),
                trip_rate_cents=cents(trip), day_rate_cents=cents(day), epf_etf=epf,
                epf_no=f"EPF{self.rng.randint(10000, 99999)}" if epf else "",
                bank_name="Bank of Ceylon", bank_branch="Colombo", account_name=self.users[key].full_name,
                account_no=str(self.rng.randint(70000000, 79999999)),
            )

    def attendance(self, today):
        """The last two months for office staff: weekdays present, a few leave/half days."""
        start = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
        rows = []
        for key in ("manager", "staff"):
            d = start
            while d <= today:
                if d.weekday() < 6:
                    roll = self.rng.random()
                    status = (
                        Attendance.Status.ABSENT if roll < 0.03
                        else Attendance.Status.LEAVE if roll < 0.07
                        else Attendance.Status.HALF_DAY if roll < 0.10
                        else Attendance.Status.PRESENT
                    )
                    present = status in (Attendance.Status.PRESENT, Attendance.Status.HALF_DAY)
                    rows.append(Attendance(
                        company=self.company, user=self.users[key], date=d, status=status,
                        check_in=time(8, self.rng.randint(0, 30)) if present else None,
                        check_out=(time(13, 0) if status == Attendance.Status.HALF_DAY else time(17, self.rng.randint(0, 45)))
                        if present else None,
                        marked_by=self.users["manager"],
                    ))
                d += timedelta(days=1)
        Attendance.objects.bulk_create(rows)

    def partners(self):
        out = []
        for name, bank, branch, acct in PARTNERS:
            out.append(PartnerOwner.objects.create(
                company=self.company, name=name, phone=f"+9471{self.rng.randint(1000000, 9999999)}",
                bank_name=bank, bank_branch=branch, bank_account_name=name, bank_account_no=acct,
                address="Sri Lanka",
            ))
        return out

    def fleet(self, today, partners):
        c = self.company
        vehicles = []
        for i, row in enumerate(VEHICLES):
            make, model, year, colour, cat, trans, fuel, seats, opt, rate, drate, km, xkm, dep, rgb = row
            partner = {1: (partners[0], "percent"), 4: (partners[0], "fixed_per_hire"), 7: (partners[1], "fixed_monthly")}.get(i)
            v = Vehicle.objects.create(
                company=c, registration_no=self.registration(i, row),
                make=make, model=model, year=year, color=colour, category=cat, transmission=trans, fuel_type=fuel,
                seats=seats, driver_option=opt, daily_rate_cents=cents(rate), daily_rate_with_driver_cents=cents(drate),
                km_limit_per_day=km, extra_km_rate_cents=cents(xkm), deposit_cents=cents(dep),
                ownership=Vehicle.Ownership.PARTNER if partner else Vehicle.Ownership.OWNED,
                current_odometer_km=self.rng.randint(40000, 160000),
                description_en=f"{year} {make} {model}, {colour.lower()}, {seats} seats. Well kept and serviced on time.",
                description_si=f"{year} {make} {model}, ආසන {seats}. හොඳින් නඩත්තු කර ඇත.",
            )
            for k, shade in enumerate((1.0, 0.8, 0.6)):
                VehiclePhoto.objects.create(
                    company=c, vehicle=v, sort_order=k,
                    image=ContentFile(photo_bytes(f"{make} {model}", rgb, shade), name=f"{model.lower().replace(' ', '-')}-{k}.jpg"),
                )
            # Papers: valid; one insurance runs out soon so the alerts have something to show.
            ins_end = today + timedelta(days=12 if i == 2 else self.rng.randint(60, 330))
            VehicleDocument.objects.create(
                company=c, vehicle=v, doc_type="insurance", provider="Sri Lanka Insurance",
                reference_no=f"MV{self.rng.randint(100000, 999999)}", issued_on=ins_end - timedelta(days=365), expires_on=ins_end,
            )
            lic_end = today + timedelta(days=self.rng.randint(40, 300))
            VehicleDocument.objects.create(
                company=c, vehicle=v, doc_type="revenue_licence", reference_no=f"RL{self.rng.randint(100000, 999999)}",
                issued_on=lic_end - timedelta(days=365), expires_on=lic_end,
            )
            VehicleDocument.objects.create(
                company=c, vehicle=v, doc_type="emission_test", provider="Laugfs Eco Sri",
                expires_on=today + timedelta(days=self.rng.randint(30, 300)),
            )
            for back in (150, 60):
                ServiceRecord.objects.create(
                    company=c, vehicle=v, service_type="regular", service_date=today - timedelta(days=back + self.rng.randint(0, 20)),
                    odometer_km=max(0, v.current_odometer_km - back * 40), garage="AutoMiraj, Colombo",
                    description="Oil and filter change, general check.", cost_cents=cents(self.rng.randint(12, 28) * 1000),
                )
            if partner:
                owner, kind = partner
                PartnerAgreement.objects.create(
                    company=c, vehicle=v, owner=owner, payout_type=kind,
                    owner_percent=Decimal("70") if kind == "percent" else None,
                    hire_amount_cents=cents(5000) if kind == "fixed_per_hire" else None,
                    monthly_amount_cents=cents(60000) if kind == "fixed_monthly" else None,
                    start_date=today - timedelta(days=HISTORY_DAYS + 30),
                )
            vehicles.append(v)
        return vehicles

    # --- Bookings --------------------------------------------------------------

    def bookings(self):
        """Walk each vehicle's calendar from six months ago to a month ahead, with gaps."""
        self.driver_busy = {d.pk: [] for d in self.drivers}
        self.completed = []
        start_day = timezone.localdate() - timedelta(days=HISTORY_DAYS)
        tz = timezone.get_current_timezone()
        for v in self.vehicles:
            day = start_day + timedelta(days=self.rng.randint(0, 6))
            odo = v.current_odometer_km - HISTORY_DAYS * 60
            while day < timezone.localdate() + timedelta(days=FUTURE_DAYS):
                days = self.rng.choice([1, 1, 2, 2, 3, 3, 4, 5, 7])
                start = datetime.combine(day, time(self.rng.choice([7, 8, 9, 10, 14])), tzinfo=tz)
                end = start + timedelta(days=days)
                odo = self.add_booking(v, start, end, odo)
                day = end.date() + timedelta(days=self.rng.randint(1, 6))
            v.current_odometer_km = max(v.current_odometer_km, odo)
            v.save(update_fields=["current_odometer_km"])
        self.reviews()

    def free_driver(self, start, end):
        options = [d for d in self.drivers if all(e <= start or s >= end for s, e in self.driver_busy[d.pk])]
        if not options:
            return None
        d = self.rng.choice(options)
        self.driver_busy[d.pk].append((start, end))
        return d

    def add_booking(self, v, start, end, odo) -> int:
        now = self.now
        with_driver = v.driver_option == "required" or (v.driver_option == "optional" and self.rng.random() < 0.35)
        driver = self.free_driver(start, end) if with_driver else None
        if with_driver and driver is None:
            return odo  # no driver free: skip this slot
        customer = self.rng.choice(self.customers)
        website = self.rng.random() < 0.7
        b = Booking(
            company=self.company, customer=customer, vehicle=v, start_at=start, end_at=end, with_driver=with_driver,
            driver=driver, source=Booking.Source.WEBSITE if website else Booking.Source.OFFICE,
            created_by=None if website else self.users["staff"],
            pickup_location=self.rng.choice(["Office", "Bandaranaike Airport", "Colombo 07", "Negombo", "Kandy"]),
        )
        booking_services._apply_quote(b, booking_services.make_quote(v, start, end, with_driver, self.bs))
        created = start - timedelta(days=self.rng.randint(2, 20), hours=self.rng.randint(0, 12))
        roll = self.rng.random()

        if end <= now:
            if roll < 0.08:  # cancelled in advance
                self.finish_cancelled(b, created)
                return odo
            driven = self.rng.randint(60, 220) * b.days
            b.status = S.COMPLETED
            b.start_odometer_km, b.end_odometer_km = odo, odo + driven
            allowed = (b.km_limit_per_day or 0) * b.days
            if b.km_limit_per_day and driven > allowed:
                b.extra_km = driven - allowed
                b.extra_km_cents = b.extra_km * b.extra_km_rate_cents
            b.submitted_at, b.confirmed_at = created, created + timedelta(minutes=20)
            b.started_at, b.completed_at = start, end
            b.save()
            self.pay(b, P.Kind.ADVANCE, b.advance_due_cents, created + timedelta(minutes=10), website)
            self.pay(b, P.Kind.BALANCE, b.grand_total_cents - b.advance_due_cents, end, False)
            self.completed.append(b)
            odo += driven
        elif start <= now:
            b.status = S.ONGOING
            b.blocks_vehicle = True
            b.start_odometer_km = odo
            b.submitted_at, b.confirmed_at, b.started_at = created, created + timedelta(minutes=20), start
            b.save()
            self.pay(b, P.Kind.ADVANCE, b.advance_due_cents, created + timedelta(minutes=10), website)
        else:
            created = min(created, now - timedelta(hours=self.rng.randint(1, 48)))
            b.blocks_vehicle = True
            b.submitted_at = created
            if roll < 0.12 and website:
                # Slip uploaded, waiting for staff to check it
                b.status = S.PAYMENT_REVIEW
                b.save()
                Payment.objects.create(
                    company=self.company, booking=b, kind=P.Kind.ADVANCE, method=P.Method.BANK_SLIP,
                    status=P.Status.REVIEW, amount_cents=b.advance_due_cents, note="Demo slip (no file)",
                )
            elif roll < 0.2 and with_driver:
                b.status = S.PENDING_APPROVAL
                b.driver = None
                self.driver_busy[driver.pk].pop()
                b.save()
                self.pay(b, P.Kind.ADVANCE, b.advance_due_cents, created + timedelta(minutes=10), website)
            else:
                b.status = S.CONFIRMED
                b.confirmed_at = created + timedelta(minutes=20)
                b.save()
                self.pay(b, P.Kind.ADVANCE, b.advance_due_cents, created + timedelta(minutes=10), website)
        Booking.objects.filter(pk=b.pk).update(created_at=created)
        return odo

    def finish_cancelled(self, b, created):
        b.status = S.CANCELLED
        b.cancelled_at = created + timedelta(days=1)
        b.cancelled_by = b.customer.user
        b.cancel_reason = self.rng.choice(["Plans changed", "Flight cancelled", "Found another option"])
        b.save()
        self.pay(b, P.Kind.ADVANCE, b.advance_due_cents, created + timedelta(minutes=10), True)
        self.pay(b, P.Kind.REFUND, b.advance_due_cents, created + timedelta(days=2), False)
        Booking.objects.filter(pk=b.pk).update(created_at=created)

    def pay(self, b, kind, amount, when, online):
        if amount <= 0:
            return
        method = (
            P.Method.BANK_SLIP if online and kind == P.Kind.ADVANCE
            else self.rng.choice([P.Method.CASH, P.Method.CASH, P.Method.CARD, P.Method.BANK_TRANSFER])
        )
        p = Payment.objects.create(
            company=self.company, booking=b, kind=kind, method=method, status=P.Status.SUCCEEDED,
            amount_cents=amount, received_at=when,
            recorded_by=None if method == P.Method.BANK_SLIP else self.users["staff"],
            reviewed_by=self.users["staff"] if method == P.Method.BANK_SLIP else None,
            reviewed_at=when if method == P.Method.BANK_SLIP else None,
        )
        Payment.objects.filter(pk=p.pk).update(created_at=when)

    def reviews(self):
        for b in self.completed:
            if self.rng.random() < 0.55:
                rating, comment = self.rng.choice(REVIEWS)
                r = Review.objects.create(
                    company=self.company, booking=b, customer=b.customer, rating=rating, comment=comment,
                    status=Review.Status.PUBLISHED if rating >= 4 else Review.Status.PENDING,
                    display_name=f"{b.customer.full_name.split()[0]} {b.customer.full_name.split()[-1][0]}.",
                    reply="Thank you, see you again!" if rating == 5 and self.rng.random() < 0.4 else "",
                )
                Review.objects.filter(pk=r.pk).update(created_at=b.completed_at + timedelta(hours=6))

    # --- Payroll ---------------------------------------------------------------

    def payroll(self, today):
        """Last month's payroll, finalized and paid, so payslips and payouts have history.
        Skipped if the company already ran payroll for that month."""
        from apps.payroll.models import PayrollRun

        last = today.replace(day=1) - timedelta(days=1)
        if PayrollRun.objects.filter(company=self.company, year=last.year, month=last.month).exists():
            self.stdout.write("Payroll for last month already exists; not adding one.")
            return
        manager = self.users["manager"]  # a sample user, so --reset can find the run
        run = payroll_services.create_run(self.company, year=last.year, month=last.month, user=manager)
        payroll_services.finalize(run, user=manager)
        for slip in run.payslips.all():
            payroll_services.mark_paid(slip, method="bank_transfer", ref="DEMO")

    # --- Output ----------------------------------------------------------------

    def report(self):
        c = self.company
        counts = {s: Booking.objects.filter(company=c, status=s).count() for s in S.values}
        self.stdout.write(self.style.SUCCESS(f"Seeded '{c.name}' (slug: {c.slug})."))
        self.stdout.write(f"  Vehicles: {Vehicle.objects.filter(company=c).count()}  "
                          f"Customers: {Customer.objects.filter(company=c).count()}  "
                          f"Bookings: {sum(counts.values())} "
                          f"({', '.join(f'{k} {v}' for k, v in counts.items() if v)})")
        self.stdout.write(f"  Website: http://{c.slug}.localhost:3000")
        self.stdout.write("  Admin portal: http://admin.localhost:3000  Driver portal: http://driver.localhost:3000")
        self.stdout.write("  Log in with one of these emails and DEMO_PASSWORD from backend/.env:")
        for key, name, role in STAFF:
            if self.users[key].phone.startswith(self.phone_prefix):
                self.stdout.write(f"    {role:8} {self.email(key)}  ({name})")
        for key, name, _ in DRIVERS:
            self.stdout.write(f"    driver   {self.email(key)}  ({name})")
        self.stdout.write("  Customers don't log in: each booking opens from its private link (admin portal → booking).")
