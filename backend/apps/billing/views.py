from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import ADMIN_ROLES, IsCompanyMember
from apps.core.views import serve_private_file
from apps.fleet.serializers import check_upload

from . import services
from .models import Invoice, PlatformSettings, Subscription
from .serializers import InvoiceSerializer, PlatformSerializer

def billing_company(request):
    """The company being billed. Unlike request.company this includes a suspended
    company, so its admins can still see and pay what it owes."""
    return request.company or getattr(request, "tenant", None)


class IsBillingAdmin(IsCompanyMember):
    allowed_roles = ADMIN_ROLES

    def has_permission(self, request, view):
        company = request.company
        request.company = billing_company(request)
        try:
            return super().has_permission(request, view)
        finally:
            request.company = company


class BillingSummaryView(APIView):
    """The company's plan, this month's estimate so far, and what is unpaid."""

    permission_classes = [IsBillingAdmin]

    def get(self, request):
        company = billing_company(request)
        sub = Subscription.objects.filter(company=company).select_related("plan").first()
        today = timezone.localdate()
        estimate = services.plan_lines(sub, today.year, today.month) if sub else []
        est_total = sum(round(line["quantity"] * line["unit_cents"]) for line in estimate)
        unpaid = Invoice.objects.filter(company=company, status=Invoice.Status.ISSUED)
        return Response(
            {
                "subscription": None
                if not sub
                else {
                    "mode": sub.mode,
                    "plan": sub.plan.name if sub.plan else None,
                    "trial_ends_on": sub.trial_ends_on,
                    "starts_on": sub.starts_on,
                    **{k: (str(v) if k == "commission_percent" else v) for k, v in sub.terms().items()},
                },
                "vehicles": services.billable_vehicles(company),
                "estimate": {
                    "lines": [
                        {"description": x["description"], "quantity": str(x["quantity"]), "unit_cents": x["unit_cents"]} for x in estimate
                    ],
                    "subtotal_cents": est_total,
                },
                "suspended": not company.is_operational,
                "unpaid_count": unpaid.count(),
                "unpaid_cents": sum(i.total_cents for i in unpaid),
                "platform": PlatformSerializer(PlatformSettings.get()).data,
            }
        )


class InvoiceViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The company's own invoices (drafts are not shown)."""

    serializer_class = InvoiceSerializer
    permission_classes = [IsBillingAdmin]
    pagination_class = None

    def get_queryset(self):
        return (
            Invoice.objects.filter(company=billing_company(self.request))
            .exclude(status__in=[Invoice.Status.DRAFT, Invoice.Status.VOID])
            .select_related("company")
            .prefetch_related("lines")
            .order_by("-issue_date", "-id")
        )

    @action(detail=True, methods=["post"])
    def upload_slip(self, request, pk=None):
        invoice = self.get_object()
        if invoice.status != Invoice.Status.ISSUED:
            raise ValidationError({"slip": _("This invoice is already settled.")})
        slip = request.FILES.get("slip")
        if not slip:
            raise ValidationError({"slip": _("Upload a photo or PDF of the bank slip.")})
        check_upload(slip)
        if invoice.payment_slip:
            invoice.payment_slip.delete(save=False)
        invoice.payment_slip = slip
        invoice.slip_uploaded_at = timezone.now()
        invoice.save(update_fields=["payment_slip", "slip_uploaded_at", "updated_at"])
        return Response(self.get_serializer(invoice).data)

    @action(detail=True, methods=["get"])
    def slip(self, request, pk=None):
        return serve_private_file(self.get_object().payment_slip)
