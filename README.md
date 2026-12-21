# TrustRide

Multi-tenant rent-a-car platform for Sri Lankan rental companies. Each company gets a
booking website (`<company>.trustride.lk`), an admin portal and a driver portal; the
platform owner manages everything from the Django admin.

| Part | Where | Tech |
|---|---|---|
| API + platform admin | `backend/` → `http://localhost:8000/api/`, `/super/` | Django 5, DRF, Celery, PostgreSQL |
| Company sites, admin portal, driver portal | `frontend/` → one app routed by host | Next.js 16 |

## How tenancy works
- One shared database. Every company-owned table extends `TenantScopedModel` (has `company`).
- The company is resolved per request by `TenantMiddleware`: the `X-Tenant` header first,
  then the subdomain. Suspended companies resolve to nothing.
- Company APIs extend `TenantScopedViewSet`, which filters every query to `request.company`
  and checks the user's `Membership`. Never use `.objects.all()` on tenant data in API code.
- Frontend: `src/proxy.ts` rewrites by host —
  `abc.<root>/si/x` → `/site/abc/si/x`, `admin.<root>` → `/admin/en`, `driver.<root>` → `/driver/en`.

## Accounts
- `User` is one person, identified by phone (stored as E.164, e.g. `+94771234567`).
- `Membership` gives a user a role in a company: owner, manager, staff, driver.
- `Customer` is a user's profile at one company, created the first time they log in there.
- **Customers** sign up on a company website with name, email, mobile and password
  (`/api/auth/signup/`). The mobile is checked once with an SMS code (`/api/auth/otp/request/`),
  so nobody can claim someone else's number. A number added earlier by the office (no password
  yet) becomes the new account, with its bookings. They then log in with email + password
  (`/api/auth/site-login/`) and see their history under *My bookings*. *Forgot password* emails a
  reset link (`/api/auth/password-reset/`, `/confirm/`; valid 3 days, works once).
- **Staff and drivers** log into the admin and driver portals with email + password
  (`/api/auth/login/`). The platform admin sets both in `/super/` → People → Users and gives the
  user a role under Memberships; only users with an active membership get in. Emails are unique
  (case ignored). Users change their own password under *My account* (admin portal, click your
  name) or *Profile* (driver portal) (`/api/auth/password/`). There is no self-service reset yet:
  the platform admin sets a new password in `/super/`.
- Platform admins use `/super/` with phone (or `superadmin` locally) + password.

## Browser sessions (`/bff`)
The browser never holds a token. Every page calls `/bff/<api path>` on its own host
(`frontend/src/app/bff/[...path]/route.ts`), which:
- keeps the JWTs in httpOnly, SameSite=Lax cookies (`tr_access`, `tr_refresh`), refreshing them
  when they expire; login responses have their tokens moved into cookies;
- on a company site (`abc.<root>`) always sends that company, whatever the browser asks;
  on the admin/driver portals forwards the company chosen in the UI (`X-Tenant`), which Django
  checks against the user's membership;
- refuses non-GET requests whose `Origin` isn't the same host;
- passes the visitor's IP on in `X-Forwarded-For`. Set Django's `NUM_PROXIES` to the number of
  proxies in front of it (1 = just the Next.js server).

Each host has its own cookies, so being logged in on a company site doesn't log you into the admin.

## Bookings and payments
- **Booking needs a customer login.** Every booking (website or office) also has a private link
  (`/<lang>/booking/<ref>?key=...`), sent by SMS and shown to staff, that opens it without
  logging in: pay, upload the slip, cancel and later review.
- When a booking is confirmed, the customer is emailed a **receipt** (booking, totals and every
  payment received). The booking page has *Print receipt* once money is in.
- A booking starts as a **draft** (price snapshotted, nothing reserved). An unpaid website draft
  expires `draft_expiry_minutes` (default 5) after it was last changed; the customer sees a
  countdown. Office drafts, and drafts with money received, wait until pickup time.
- Once money is in (or a bank slip is waiting) a booking is **never cancelled automatically**. A
  customer's cancel becomes a **cancel request**: the vehicle is freed for others at once, staff
  are notified, and staff cancel the booking by hand (refund per `free_cancellation_days`, judged
  at the time of the request).
- There is no online card payment. Customers pay the advance by bank transfer and upload the
  slip, which holds the vehicle for `bank_slip_hold_hours` while staff check it; staff can also
  record cash, card or bank-transfer payments at the office, and "hold" a draft for
  `payment_hold_minutes`. A PostgreSQL exclusion constraint makes double-booking impossible.
- The advance (`advance_percent`, at least `min_advance_cents`) confirms the booking. Bookings
  with a driver go to **pending approval** first; staff pick a driver (who can't be double-booked
  either) and confirm, which sends the customer the confirmation SMS/email.
- Trip start/end record odometer readings; km over `km_limit_per_day × days` is charged at the
  vehicle's extra-km rate.
- Cancelling at least `free_cancellation_days` before pickup makes the advance refundable;
  owners/managers record the refund.
- A slip approved after its hold expired (and the vehicle was taken) is kept and the booking is
  flagged "needs attention".
- Settings per company: admin portal → Booking settings.

## Quick start (Makefile)
Run `make` to list every task.

```bash
# Everything in Docker
make up                 # builds and starts db, redis, api, worker, beat, web

# Local with hot reload (Postgres + Redis from Docker, or your own)
make services           # optional: start only Postgres + Redis in Docker
make setup              # .env files, uv sync, pnpm install, migrate
make dev                # Django on :8000 and Next.js on :3000 together
```

Both create a platform admin (no other data): log into `http://localhost:8000/super/` as
`superadmin` / `userpassword`. This only works with `DEBUG=true`; the login name and password
come from `DEV_SUPERADMIN_LOGIN` / `DEV_SUPERADMIN_PASSWORD` (phone: `DEV_SUPERADMIN_PHONE`).

Sample data (DEBUG only), for trying things out:

```bash
make seed c=j-k         # add sample vehicles, partners, staff, drivers, customers, 6 months of
                        # bookings, payments, reviews, attendance and last month's payroll
make seed c=j-k reset=1 # replace the sample data
make unseed c=j-k       # remove it again (the company's own records are never touched)
make seed               # or: a separate new company "Ceylon Drive Rentals" (slug demo)
```

Sample staff and drivers log in with `<role>.<slug without dashes>@trustride.test` (printed at
the end) and `DEMO_PASSWORD`. Docker: `make seed-docker c=j-k`.

## Run locally without Docker
Needs Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 24, pnpm, PostgreSQL. Redis is optional
in dev when `CELERY_TASK_ALWAYS_EAGER=true`.

```bash
# backend
cd backend
cp .env.example .env            # set DATABASE_URL
uv sync
uv run python manage.py migrate
uv run python manage.py createsuperuser   # phone + password, for /super/
uv run python manage.py runserver

# frontend (another terminal)
cd frontend
cp .env.example .env.local
pnpm install
pnpm dev
```

Create a company in `/super/` (e.g. slug `abc`), then open `http://abc.localhost:3000`
(company site) or `http://admin.localhost:3000` (admin portal). Run a Celery worker and beat
(`uv run celery -A config worker -B`) for hold/draft expiry and fleet alerts, or set
`CELERY_TASK_ALWAYS_EAGER=true` for notifications without a worker.
With `SMS_BACKEND=console` SMS messages (including each booking's private link) are printed in
the Django terminal.

## Run with Docker
```bash
cp backend/.env.example backend/.env
docker compose up --build
docker compose exec api python manage.py createsuperuser
```

## Tests
```bash
cd backend && uv run pytest
cd frontend && pnpm lint && pnpm build
```

## Company websites
- Each company edits its site in the admin portal → Website: template (Classic, Split,
  Minimal), brand colour, logo, main photo, texts in English and Sinhala (empty Sinhala falls
  back to English), contact details, "why choose us" points and FAQs.
- Content lives in `apps/sites` (`SiteSettings`, `SiteHighlight`, `SiteFaq`) and is served
  to the site by `GET /api/public/site/`.
- Templates share the same sections (`frontend/src/components/site/home-sections.tsx`);
  the brand colour is applied through the `--brand` CSS variable and `.brand-*` classes.
- Unknown or suspended company subdomains get an HTTP 404 from `src/proxy.ts`
  (company lookups are cached for 60 s).

## Drivers and the driver portal

- **Office** (`admin.<domain>/<lang>/drivers`): add a driver by mobile number and name. The person is found or created by phone and given the `driver` role. Before they can use the driver portal, the platform admin sets their email and password in `/super/`. The office records licence details and a private licence copy, adds leave, and sees each driver's trips. Owners and managers can edit; staff can view.
- **Driver portal** (`driver.<domain>`, email + password login, built for phones): upcoming and finished trips, the customer's phone during the trip, **start trip** (odometer reading, allowed from 12 hours before pickup), **finish trip** (odometer), **record cash collected** (balance only), own leave days, and licence status.
- **Rules:** a driver can't be assigned a trip on a leave day or after their licence expires, and leave can't be added over an assigned trip. Licence expiry alerts go to owners, managers and the driver through the daily fleet-alert task.
- **Notifications:** drivers get an in-app notice and an SMS, in their own language, when a trip is assigned, moved to another driver or cancelled. No Firebase or push service is needed. Browser push (web push with VAPID keys, no Firebase account) can be added later.

## Payroll

- **Pay details** (Payroll → Pay details, owners and managers only): any team member can be paid a monthly salary, a rate per completed trip, a rate per trip day, or any mix, plus fixed monthly allowances. EPF/ETF is switched on per person, and each allowance can count towards EPF. Bank details are kept for the transfer list.
- **Attendance** (all office staff): a daily sheet. Unmarked days count as present. An absent day deducts monthly salary ÷ the no-pay divisor (30 by default); a half day deducts half of that. The sheet shows who is on a trip or on driver leave.
- **Monthly run:** "Calculate" builds a draft payslip for everyone on payroll from pay details, attendance and the trips they finished that month (by completion time, Sri Lanka time). In a draft you can add extra earnings or deductions (overtime, bonus, salary advance) and recalculate; extra lines are kept. **Finalize** locks the month and notifies each person; then payslips can be marked paid. The run page shows EPF (8% + 12%) and ETF (3%) totals for remittance, and **Download CSV** gives the list for the bank transfer (it opens in Excel with Sinhala names intact).
- **Payslips:** staff see theirs under *My payslips* in the admin portal; drivers see theirs in the driver portal. Account numbers are shown only as their last 4 digits. **Print / Save as PDF** uses the browser's print dialog, which renders Sinhala correctly without server-side fonts.
- Rates (EPF/ETF %, no-pay divisor, employer EPF no.) are under Payroll → Settings. A run copies the rates when it is calculated, so later changes don't alter finalized payslips.

## Reviews, reports and platform billing

- **Reviews:** after a trip is complete the customer can rate it (1–5 stars) from *My bookings*. 4–5 star reviews go on the website automatically (switch this off under Reviews to approve each one). Lower ratings never appear publicly; the database itself refuses to publish them. A 1–2 star review emails the owners and managers. Owners and managers can reply (the reply shows under the review) or hide any review. The website shows only a short name ("Nimal S.").
- **Reports** (owners and managers, by month):
  - *Overview:* money earned from finished trips (final price incl. extra km and charges), cash received less refunds, unpaid balances, bookings, website share, average rating, and a 12-month trend.
  - *Vehicles:* trips, days rented, share of the month rented, earnings, and the partner owner's share against yours.
  - *Partner payouts:* what you owe each vehicle owner (percentage of earnings, or a fixed monthly amount prorated for part months), with a CSV.
- **Platform billing** (set up by the platform in Django admin → Platform billing):
  - A *plan* combines a monthly fee, a fee per vehicle above an included number, and a commission % on finished trips; any part can be 0. A company's *subscription* picks a plan, can override any figure, has a trial end date, or is set to *manual* (you type invoice lines) or *free*.
  - On the 1st of each month a task bills last month (prorated for trials and part months), numbers the invoices (TR-2026-0001…) and notifies the company. Set "auto issue" off in Platform settings to review drafts first.
  - Companies see their plan, this month's estimate and invoices under *Billing*, and can upload a bank slip. You mark invoices paid in Django admin. Overdue invoices remind the company weekly. Suspending a company (Companies → status) takes its site and portals offline.
  - Tax (e.g. VAT) and the bank details printed on invoices are in Platform settings.

## Translations
- Frontend text: `frontend/src/lib/i18n/dictionaries/{en,si}.ts`
- Backend text (SMS, emails, API errors): `backend/locale/si/LC_MESSAGES/django.po`, then
  `uv run python manage.py compilemessages -l si --ignore=.venv`
- Sinhala strings were machine-written; have a native speaker review them before launch.
