from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts import views as accounts
from apps.companies.views import CurrentCompanyView


def health(_request):
    return JsonResponse({"status": "ok"})


api = [
    path("health/", health),
    path("auth/otp/request/", accounts.OTPRequestView.as_view()),
    path("auth/otp/verify/", accounts.OTPVerifyView.as_view()),
    path("auth/login/", accounts.PasswordLoginView.as_view()),
    path("auth/refresh/", TokenRefreshView.as_view()),
    path("auth/me/", accounts.MeView.as_view()),
    path("public/company/", CurrentCompanyView.as_view()),
]

urlpatterns = [
    path("super/", admin.site.urls),  # platform admin (Django admin)
    path("api/", include(api)),
]
