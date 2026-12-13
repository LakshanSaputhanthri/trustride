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
- `Customer` is a user's profile at one company; it's created on first login to that site.
- Login is by SMS code (`/api/auth/otp/request/`, `/api/auth/otp/verify/`).
  `portal: "site"` signs customers up; `portal: "staff"` only logs in existing members.
  Staff may also set a password (`/api/auth/login/`). Platform admins use `/super/`.
- OTP limits: 6 digits, 5-minute expiry, 5 attempts, 60 s resend cooldown, 10 per phone per day,
  plus per-IP rate limits.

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

Create a company in `/super/` (e.g. slug `abc`), then open `http://abc.localhost:3000`.
With `SMS_BACKEND=console` the login code is printed in the Django terminal.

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

## Translations
- Frontend text: `frontend/src/lib/i18n/dictionaries/{en,si}.ts`
- Backend text (SMS, API errors): `backend/locale/si/LC_MESSAGES/django.po`, then
  `uv run python manage.py compilemessages -l si --ignore=.venv`
- Sinhala strings were machine-written; have a native speaker review them before launch.
