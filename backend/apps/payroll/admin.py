from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import PayProfile, PayrollRun, PayrollSettings


@admin.register(PayrollSettings)
class PayrollSettingsAdmin(ModelAdmin):
    list_display = ["company", "epf_employee_rate", "epf_employer_rate", "etf_rate", "no_pay_divisor"]


@admin.register(PayProfile)
class PayProfileAdmin(ModelAdmin):
    list_display = ["__str__", "company", "designation", "epf_etf", "is_active"]
    list_filter = ["company", "epf_etf", "is_active"]
    exclude = ["account_no"]


@admin.register(PayrollRun)
class PayrollRunAdmin(ModelAdmin):
    list_display = ["__str__", "company", "status", "finalized_at"]
    list_filter = ["company", "status"]
