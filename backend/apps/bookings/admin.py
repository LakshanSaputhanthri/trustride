from django.contrib import admin
from unfold.admin import ModelAdmin, TabularInline

from apps.payments.models import Payment

from .models import Booking, BookingSettings


class PaymentInline(TabularInline):
    model = Payment
    extra = 0
    fields = ["kind", "method", "status", "amount_cents", "created_at"]
    readonly_fields = fields
    can_delete = False


@admin.register(Booking)
class BookingAdmin(ModelAdmin):
    list_display = ["reference", "company", "vehicle", "customer", "status", "start_at", "end_at", "total_cents", "needs_attention"]
    list_filter = ["company", "status", "needs_attention", "source"]
    search_fields = ["reference", "customer__user__phone", "vehicle__registration_no"]
    date_hierarchy = "start_at"
    readonly_fields = [f.name for f in Booking._meta.fields]
    inlines = [PaymentInline]

    def has_add_permission(self, request):
        return False  # bookings must go through the booking rules


@admin.register(BookingSettings)
class BookingSettingsAdmin(ModelAdmin):
    list_display = ["company", "advance_percent", "payhere_enabled", "payhere_sandbox"]
    exclude = ["payhere_merchant_secret"]
