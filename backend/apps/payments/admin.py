from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(ModelAdmin):
    list_display = ["order_id", "booking", "company", "kind", "method", "status", "amount_cents", "created_at"]
    list_filter = ["company", "kind", "method", "status"]
    search_fields = ["order_id", "booking__reference", "gateway_ref"]
    readonly_fields = [f.name for f in Payment._meta.fields]

    def has_add_permission(self, request):
        return False
