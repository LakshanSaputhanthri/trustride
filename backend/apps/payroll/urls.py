from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("payroll/profiles", views.PayProfileViewSet, basename="pay-profile")
router.register("payroll/attendance", views.AttendanceViewSet, basename="attendance")
router.register("payroll/runs", views.PayrollRunViewSet, basename="payroll-run")
router.register("payroll/payslips", views.PayslipViewSet, basename="payslip")
router.register("my/payslips", views.MyPayslipViewSet, basename="my-payslip")
urlpatterns = [path("payroll/settings/", views.PayrollSettingsView.as_view()), *router.urls]
