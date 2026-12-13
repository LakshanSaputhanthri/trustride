from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import DriverLeave, DriverProfile


@admin.register(DriverProfile)
class DriverProfileAdmin(ModelAdmin):
    list_display = ["__str__", "company", "licence_no", "licence_expires_on", "employment_type"]
    list_filter = ["company", "employment_type"]
    search_fields = ["user__full_name", "user__phone", "licence_no"]
    exclude = ["licence_file"]


@admin.register(DriverLeave)
class DriverLeaveAdmin(ModelAdmin):
    list_display = ["driver", "company", "start_date", "end_date", "reason"]
    list_filter = ["company"]
