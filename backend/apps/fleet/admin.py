"""Platform-admin views of company fleets (support and troubleshooting).
Companies manage their own fleet in the company admin portal."""

from django.contrib import admin
from unfold.admin import ModelAdmin, TabularInline

from .models import (
    OdometerReading,
    PartnerAgreement,
    PartnerOwner,
    ServiceRecord,
    Vehicle,
    VehicleDocument,
    VehiclePhoto,
)


class PhotoInline(TabularInline):
    model = VehiclePhoto
    extra = 0
    fields = ["image", "sort_order"]


class DocumentInline(TabularInline):
    model = VehicleDocument
    extra = 0
    fields = ["doc_type", "reference_no", "provider", "expires_on", "file"]


@admin.register(Vehicle)
class VehicleAdmin(ModelAdmin):
    list_display = ["registration_no", "make", "model", "company", "ownership", "status", "daily_rate_cents"]
    list_filter = ["company", "status", "ownership", "category", "driver_option"]
    search_fields = ["registration_no", "make", "model", "company__name"]
    readonly_fields = ["current_odometer_km", "created_at", "updated_at"]
    inlines = [PhotoInline, DocumentInline]


@admin.register(PartnerOwner)
class PartnerOwnerAdmin(ModelAdmin):
    list_display = ["name", "phone", "company", "is_active"]
    list_filter = ["company", "is_active"]
    search_fields = ["name", "phone", "nic"]


@admin.register(PartnerAgreement)
class PartnerAgreementAdmin(ModelAdmin):
    list_display = ["vehicle", "owner", "payout_type", "owner_percent", "monthly_amount_cents", "start_date", "end_date"]
    list_filter = ["company", "payout_type"]
    search_fields = ["vehicle__registration_no", "owner__name"]


@admin.register(VehicleDocument)
class VehicleDocumentAdmin(ModelAdmin):
    list_display = ["vehicle", "doc_type", "reference_no", "expires_on", "company"]
    list_filter = ["company", "doc_type"]
    search_fields = ["vehicle__registration_no", "reference_no"]
    date_hierarchy = "expires_on"


@admin.register(ServiceRecord)
class ServiceRecordAdmin(ModelAdmin):
    list_display = ["vehicle", "service_type", "service_date", "odometer_km", "cost_cents", "company"]
    list_filter = ["company", "service_type"]
    search_fields = ["vehicle__registration_no", "garage"]


@admin.register(OdometerReading)
class OdometerReadingAdmin(ModelAdmin):
    list_display = ["vehicle", "reading_km", "source", "recorded_at", "recorded_by"]
    list_filter = ["company", "source"]
    search_fields = ["vehicle__registration_no"]
    readonly_fields = [f.name for f in OdometerReading._meta.fields]

    def has_add_permission(self, request):
        return False
