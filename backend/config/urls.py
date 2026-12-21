from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path, re_path
from django.views.static import serve
from rest_framework.routers import SimpleRouter
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts import views as accounts
from apps.bookings import urls as booking_urls
from apps.companies.views import CurrentCompanyView
from apps.fleet.urls import public_urlpatterns as fleet_public
from apps.notifications.views import NotificationViewSet
from apps.drivers import urls as driver_urls
from apps.feedback import urls as feedback_urls
from apps.payroll import urls as payroll_urls
from apps.sites import urls as site_urls


def health(_request):
    return JsonResponse({"status": "ok"})


notifications = SimpleRouter()
notifications.register("notifications", NotificationViewSet, basename="notification")

api = [
    path("health/", health),
    path("auth/otp/request/", accounts.OTPRequestView.as_view()),
    path("auth/otp/verify/", accounts.OTPVerifyView.as_view()),
    path("auth/login/", accounts.PasswordLoginView.as_view()),
    path("auth/site-login/", accounts.SiteLoginView.as_view()),
    path("auth/signup/", accounts.SiteSignupView.as_view()),
    path("auth/password-reset/", accounts.PasswordResetRequestView.as_view()),
    path("auth/password-reset/confirm/", accounts.PasswordResetConfirmView.as_view()),
    path("auth/password/", accounts.PasswordChangeView.as_view()),
    path("auth/refresh/", TokenRefreshView.as_view()),
    path("auth/me/", accounts.MeView.as_view()),
    path("public/company/", CurrentCompanyView.as_view()),
    path("public/", include(fleet_public)),
    path("public/", include(booking_urls.public_urlpatterns)),
    path("public/", include(site_urls.public_urlpatterns)),
    path("public/", include(feedback_urls.public_urlpatterns)),
    path("", include(site_urls.urlpatterns)),
    path("", include(driver_urls.urlpatterns)),
    path("driver/", include(driver_urls.driver_urlpatterns)),
    path("", include(payroll_urls.urlpatterns)),
    path("", include(feedback_urls.urlpatterns)),
    path("", include("apps.reports.urls")),
    path("", include("apps.billing.urls")),
    path("my/", include(booking_urls.customer_urlpatterns)),
    path("", include(booking_urls.admin_urlpatterns)),
    path("fleet/", include("apps.fleet.urls")),
    path("", include(notifications.urls)),
]

urlpatterns = [
    path("super/", admin.site.urls),  # platform admin (Django admin)
    path("api/", include(api)),
]

if settings.DEBUG:
    # Dev only: serve public uploads (vehicle photos). Private documents are never
    # served by URL, only through the permission-checked API endpoints.
    urlpatterns += [
        re_path(r"^media/(?P<path>public/.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
