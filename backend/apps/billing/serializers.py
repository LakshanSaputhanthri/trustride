from rest_framework import serializers

from .models import Invoice, InvoiceLine, PlatformSettings


class LineSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceLine
        fields = ["description", "quantity", "unit_cents", "amount_cents"]


class InvoiceSerializer(serializers.ModelSerializer):
    lines = LineSerializer(many=True, read_only=True)
    has_slip = serializers.SerializerMethodField()
    company_name = serializers.CharField(source="company.name", read_only=True)
    company_address = serializers.CharField(source="company.address", read_only=True)
    overdue = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = [
            "id", "number", "year", "month", "status", "issue_date", "due_date", "subtotal_cents", "tax_label",
            "tax_percent", "tax_cents", "total_cents", "notes", "paid_at", "payment_ref", "lines", "has_slip",
            "slip_uploaded_at", "company_name", "company_address", "overdue",
        ]

    def get_has_slip(self, obj):
        return bool(obj.payment_slip)

    def get_overdue(self, obj):
        from django.utils import timezone

        return obj.status == Invoice.Status.ISSUED and obj.due_date is not None and obj.due_date < timezone.localdate()


class PlatformSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlatformSettings
        fields = ["business_name", "address", "email", "phone", "registration_no", "tax_no", "payment_instructions"]
