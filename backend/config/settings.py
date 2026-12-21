"""TrustRide Django settings. All environment-specific values come from env vars / .env."""

from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGIN_REGEXES=(list, [r"^http://([a-z0-9-]+\.)?localhost:3000$"]),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY", default="dev-insecure-key-change-me-in-production-0123456789")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

INSTALLED_APPS = [
    "unfold",  # must come before django.contrib.admin
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "django_filters",
    "corsheaders",
    "apps.core",
    "apps.companies",
    "apps.accounts",
    "apps.notifications",
    "apps.fleet",
    "apps.bookings",
    "apps.payments",
    "apps.sites",
    "apps.drivers",
    "apps.payroll",
    "apps.feedback",
    "apps.reports",
    "apps.billing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.companies.middleware.TenantMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db("DATABASE_URL", default="postgres://trustride:trustride@localhost:5432/trustride"),
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- i18n: English + Sinhala; all times stored UTC, shown in Colombo time ---
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("si", "සිංහල")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Asia/Colombo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Cache backs DRF throttling; use Redis in production so limits hold across workers.
CACHES = {
    "default": (
        {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": env("CACHE_URL")}
        if env("CACHE_URL", default="")
        else {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
    )
}

# --- Multi-tenancy ---
# Root domain for company sites: abc.<ROOT_DOMAIN>. The frontend also sends X-Tenant.
TENANT_ROOT_DOMAIN = env("TENANT_ROOT_DOMAIN", default="localhost")
TENANT_HEADER = "HTTP_X_TENANT"
# Subdomains that are never company slugs.
RESERVED_SUBDOMAINS = {"www", "api", "admin", "driver", "super", "app", "static", "media", "mail"}

# --- REST framework / JWT ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "DEFAULT_THROTTLE_RATES": {"otp_request": "5/hour", "otp_verify": "20/hour", "password_login": "20/hour", "signup": "10/hour", "password_reset": "10/hour"},
    # How many proxies (load balancer, the Next.js /bff bridge) sit in front of Django
    # and append to X-Forwarded-For. Throttles key on the client address they report.
    "NUM_PROXIES": env.int("NUM_PROXIES", default=1),
}
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=30),
    "ROTATE_REFRESH_TOKENS": True,
}

CORS_ALLOWED_ORIGIN_REGEXES = env("CORS_ALLOWED_ORIGIN_REGEXES")
CORS_ALLOW_HEADERS = (
    "accept",
    "authorization",
    "content-type",
    "accept-language",
    "x-tenant",
)

# --- Phone OTP ---
DEFAULT_PHONE_REGION = "LK"
OTP_LENGTH = 6
OTP_TTL_SECONDS = 300
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_MAX_PER_PHONE_PER_DAY = 10
# "console" prints the SMS to the log (dev); "notifylk" sends via Notify.lk.
AUTHENTICATION_BACKENDS = ["apps.accounts.backends.PhoneBackend"]

SMS_BACKEND = env("SMS_BACKEND", default="console")
# Local testing only: every login code is this value. Ignored unless DEBUG is on and SMS
# goes to the console, so it can never apply where real SMS are sent.
OTP_FIXED_CODE = env("OTP_FIXED_CODE", default="000000") if DEBUG and SMS_BACKEND == "console" else ""

# Local testing only: `manage.py create_dev_superadmin` makes this platform admin, and the
# login name below works in place of its phone. Ignored unless DEBUG is on.
DEV_SUPERADMIN_LOGIN = env("DEV_SUPERADMIN_LOGIN", default="superadmin") if DEBUG else ""
DEV_SUPERADMIN_PHONE = env("DEV_SUPERADMIN_PHONE", default="+94770000000")
DEV_SUPERADMIN_PASSWORD = env("DEV_SUPERADMIN_PASSWORD", default="") if DEBUG else ""
# Password for the sample staff and drivers made by `manage.py seed_demo` (DEBUG only).
DEMO_PASSWORD = env("DEMO_PASSWORD", default="demo12345") if DEBUG else ""
NOTIFYLK_USER_ID = env("NOTIFYLK_USER_ID", default="")
NOTIFYLK_API_KEY = env("NOTIFYLK_API_KEY", default="")
NOTIFYLK_SENDER_ID = env("NOTIFYLK_SENDER_ID", default="NotifyDEMO")

# --- Email ---
# consolemail:// prints emails to the log; use smtp+tls://user:pass@host:587 in production.
vars().update(env.email_url("EMAIL_URL", default="consolemail://"))
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="TrustRide <no-reply@trustride.lk>")

# --- Fleet alerts ---
# A document alert is sent once per bucket: 30, 14, 7 and 1 day(s) before expiry, then on expiry.
DOCUMENT_ALERT_DAYS = [30, 14, 7, 1]
SERVICE_DUE_SOON_KM = 500
SERVICE_DUE_SOON_DAYS = 14

# --- Public URLs (used in emails and SMS) ---
# Company websites: SITE_URL_TEMPLATE.format(slug="abc") -> http://abc.localhost:3000
SITE_URL_TEMPLATE = env("SITE_URL_TEMPLATE", default="http://{slug}.localhost:3000")

# --- Celery ---
CELERY_BROKER_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_BEAT_SCHEDULE = {
    "booking-holds": {
        "task": "apps.bookings.tasks.release_expired_holds",
        "schedule": 300,  # every 5 minutes
    },
    "booking-drafts": {
        "task": "apps.bookings.tasks.expire_old_drafts",
        "schedule": 60,  # every minute: unpaid website drafts expire after a few minutes
    },
    "fleet-alerts-daily": {
        "task": "apps.fleet.tasks.send_fleet_alerts",
        "schedule": crontab(hour=7, minute=0),  # 7am Colombo time
    },
    "billing-monthly": {
        "task": "apps.billing.tasks.monthly_billing",
        "schedule": crontab(day_of_month=1, hour=3, minute=0),
    },
    "billing-vehicle-counts-daily": {
        "task": "apps.billing.tasks.record_vehicle_counts",
        "schedule": crontab(hour=23, minute=50),  # month's last run = month-end count
    },
    "billing-overdue-daily": {
        "task": "apps.billing.tasks.overdue_reminders",
        "schedule": crontab(hour=9, minute=0),
    },
}

# --- Django admin (platform super-admin) ---
from config.admin import UNFOLD_ADMIN_UI  # noqa: E402

UNFOLD = UNFOLD_ADMIN_UI

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"apps": {"handlers": ["console"], "level": "INFO"}},
}
