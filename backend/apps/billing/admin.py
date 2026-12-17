from django import forms
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html
from unfold.admin import ModelAdmin, TabularInline

from apps.core.views import serve_private_file

from . import services
from .models import Invoice, InvoiceLine, Plan, PlatformSettings, Subscription


@admin.register(PlatformSettings)
class PlatformSettingsAdmin(ModelAdmin):
    def has_add_permission(self, request):
        return not PlatformSettings.objects.exists()


@admin.register(Plan)
class PlanAdmin(ModelAdmin):
    list_display = ["name", "monthly_fee_cents", "included_vehicles", "per_vehicle_cents", "commission_percent", "is_active"]
    list_editable = ["is_active"]


@admin.register(Subscription)
class SubscriptionAdmin(ModelAdmin):
    list_display = ["company", "mode", "plan", "starts_on", "trial_ends_on"]
    list_filter = ["mode", "plan"]
    autocomplete_fields = ["company"]
    actions = ["bill_last_month"]

    @admin.action(description="Create last month's invoice (draft)")
    def bill_last_month(self, request, queryset):
        today = timezone.localdate()
        y, m = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
        made = sum(1 for s in queryset if services.create_monthly_invoice(s.company, y, m))
        self.message_user(request, f"{made} draft invoice(s) created for {y}-{m:02d}.", messages.SUCCESS)


class LineInline(TabularInline):
    model = InvoiceLine
    extra = 1
    fields = ["description", "quantity", "unit_cents", "amount_cents", "sort_order"]
    readonly_fields = ["amount_cents"]

    def has_change_permission(self, request, obj=None):
        return obj is None or obj.status == Invoice.Status.DRAFT

    has_add_permission = has_delete_permission = has_change_permission


class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ["company", "year", "month", "notes", "payment_ref"]


@admin.register(Invoice)
class InvoiceAdmin(ModelAdmin):
    form = InvoiceForm
    list_display = ["__str__", "company", "period", "status", "total_cents", "due_date", "slip"]
    list_filter = ["status", "company"]
    search_fields = ["number", "company__name"]
    inlines = [LineInline]
    readonly_fields = ["status", "number", "issue_date", "due_date", "subtotal_cents", "tax_cents", "total_cents", "paid_at", "slip_link"]
    actions = ["issue_invoices", "mark_paid", "void"]

    @admin.display(description="Period")
    def period(self, obj):
        return f"{obj.year}-{obj.month:02d}" if obj.year else "-"

    @admin.display(description="Slip", boolean=True)
    def slip(self, obj):
        return bool(obj.payment_slip)

    @admin.display(description="Payment slip")
    def slip_link(self, obj):
        if not obj.payment_slip:
            return "-"
        return format_html('<a href="{}" target="_blank">Open slip</a>', reverse("admin:billing_invoice_slip", args=[obj.pk]))

    def get_urls(self):
        extra = [path("<int:pk>/slip/", self.admin_site.admin_view(self.slip_view), name="billing_invoice_slip")]
        return extra + super().get_urls()

    def slip_view(self, request, pk):
        if not self.has_view_permission(request):
            raise PermissionDenied
        return serve_private_file(get_object_or_404(Invoice, pk=pk).payment_slip)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if form.instance.status == Invoice.Status.DRAFT:
            services.recalc_totals(form.instance)

    @admin.action(description="Issue selected drafts (numbers them and tells the company)")
    def issue_invoices(self, request, queryset):
        n = 0
        for inv in queryset.filter(status=Invoice.Status.DRAFT):
            services.issue(inv)
            n += 1
        self.message_user(request, f"{n} invoice(s) issued.", messages.SUCCESS)

    @admin.action(description="Mark selected as paid")
    def mark_paid(self, request, queryset):
        for inv in queryset.filter(status=Invoice.Status.ISSUED):
            services.mark_paid(inv)
        self.message_user(request, "Marked as paid.", messages.SUCCESS)

    @admin.action(description="Cancel (void) selected")
    def void(self, request, queryset):
        queryset.exclude(status=Invoice.Status.PAID).update(status=Invoice.Status.VOID)

