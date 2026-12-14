import csv

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Membership
from apps.accounts.permissions import ADMIN_ROLES, IsCompanyMember, has_company_role
from apps.core.views import ServiceErrors, TenantScopedViewSet

from . import services
from .models import Attendance, PayProfile, PayrollRun, PayrollSettings, Payslip
from .serializers import (
    AdjustmentSerializer,
    AttendanceBulkSerializer,
    AttendanceSerializer,
    PayProfileSerializer,
    PayrollRunSerializer,
    PayrollSettingsSerializer,
    PayslipSerializer,
)

IsPayrollAdmin = has_company_role(*ADMIN_ROLES)


class PayrollSettingsView(APIView):
    permission_classes = [IsPayrollAdmin]

    def get(self, request):
        return Response(PayrollSettingsSerializer(PayrollSettings.for_company(request.company)).data)

    def patch(self, request):
        obj = PayrollSettings.for_company(request.company)
        ser = PayrollSettingsSerializer(obj, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)


class PayProfileViewSet(TenantScopedViewSet):
    """Pay details. Salaries are private: owners and managers only."""

    queryset = PayProfile.objects.select_related("user").prefetch_related("allowances")
    serializer_class = PayProfileSerializer
    read_roles = write_roles = delete_roles = ADMIN_ROLES
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    @action(detail=False, methods=["get"])
    def candidates(self, request):
        """Company members who don't have pay details yet."""
        have = PayProfile.objects.for_company(request.company).values_list("user_id", flat=True)
        members = (
            Membership.objects.filter(company=request.company, is_active=True)
            .exclude(user_id__in=have)
            .select_related("user")
        )
        return Response(
            [{"id": m.user_id, "name": m.user.full_name or m.user.phone, "phone": m.user.phone, "role": m.role} for m in members]
        )


class AttendanceViewSet(TenantScopedViewSet):
    """Daily attendance. Office staff can mark it."""

    queryset = Attendance.objects.all()
    serializer_class = AttendanceSerializer
    pagination_class = None
    filterset_fields = ["user", "date"]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("from"):
            qs = qs.filter(date__gte=p["from"])
        if p.get("to"):
            qs = qs.filter(date__lte=p["to"])
        return qs

    def create(self, request, *args, **kwargs):
        raise ValidationError(_("Use the attendance sheet."))

    @action(detail=False, methods=["post"])
    def bulk(self, request):
        """Save one day's sheet: {date, items: [{user, status, check_in, check_out, note}]}."""
        ser = AttendanceBulkSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        day = ser.validated_data["date"]
        if day > timezone.localdate():
            raise ValidationError({"date": _("You can't mark attendance for a future date.")})
        company = request.company
        on_payroll = set(PayProfile.objects.for_company(company).values_list("user_id", flat=True))
        if any(PayrollRun.objects.for_company(company).filter(year=day.year, month=day.month, status="finalized")):
            raise ValidationError({"date": _("Payroll for this month is finalized.")})
        with transaction.atomic():
            for item in ser.validated_data["items"]:
                if item["user"] not in on_payroll:
                    raise ValidationError({"items": _("Add pay details for this person first.")})
                Attendance.objects.update_or_create(
                    company=company,
                    user_id=item["user"],
                    date=day,
                    defaults={
                        "status": item["status"],
                        "check_in": item.get("check_in"),
                        "check_out": item.get("check_out"),
                        "note": item.get("note", ""),
                        "marked_by": request.user,
                    },
                )
        qs = Attendance.objects.for_company(company).filter(date=day)
        return Response(AttendanceSerializer(qs, many=True).data)

    @action(detail=False, methods=["get"])
    def sheet(self, request):
        """Everyone on payroll for one day, with what's marked and driver leave/trips."""
        from datetime import date as Date

        from apps.bookings.models import Booking
        from apps.drivers.models import DriverLeave

        try:
            day = Date.fromisoformat(request.query_params.get("date", ""))
        except ValueError:
            day = timezone.localdate()
        company = request.company
        profiles = PayProfile.objects.for_company(company).filter(is_active=True).select_related("user")
        marked = {a.user_id: a for a in Attendance.objects.for_company(company).filter(date=day)}
        on_leave = set(
            DriverLeave.objects.for_company(company).filter(start_date__lte=day, end_date__gte=day).values_list("driver_id", flat=True)
        )
        driving = set(
            Booking.objects.for_company(company)
            .filter(blocks_vehicle=True, start_at__date__lte=day, end_at__date__gte=day, driver__isnull=False)
            .values_list("driver_id", flat=True)
        )
        rows = []
        for p in profiles:
            a = marked.get(p.user_id)
            rows.append(
                {
                    "user": p.user_id,
                    "name": p.user.full_name or p.user.phone,
                    "designation": p.designation,
                    "record": AttendanceSerializer(a).data if a else None,
                    "driver_leave": p.user_id in on_leave,
                    "on_trip": p.user_id in driving,
                }
            )
        return Response({"date": day, "rows": rows})


class PayrollRunViewSet(TenantScopedViewSet):
    queryset = PayrollRun.objects.all()
    serializer_class = PayrollRunSerializer
    read_roles = write_roles = delete_roles = ADMIN_ROLES
    http_method_names = ["get", "post", "delete", "head", "options"]

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        run = services.create_run(request.company, year=ser.validated_data["year"], month=ser.validated_data["month"], user=request.user)
        return Response(self.get_serializer(run).data, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        if instance.status != PayrollRun.Status.DRAFT:
            raise ValidationError({"status": _("A finalized payroll can't be deleted.")})
        instance.delete()

    @action(detail=True, methods=["get"])
    def payslips(self, request, pk=None):
        run = self.get_object()
        return Response(PayslipSerializer(run.payslips.select_related("run", "company"), many=True).data)

    @action(detail=True, methods=["post"])
    def recalculate(self, request, pk=None):
        with ServiceErrors():
            run = services.recalculate(self.get_object())
        return Response(self.get_serializer(run).data)

    @action(detail=True, methods=["post"])
    def finalize(self, request, pk=None):
        with ServiceErrors():
            run = services.finalize(self.get_object(), user=request.user)
        return Response(self.get_serializer(run).data)

    @action(detail=True, methods=["get"])
    def export(self, request, pk=None):
        """CSV for the bank transfer / records."""
        run = self.get_object()
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="payroll-{run}.csv"'
        resp.write("﻿")  # so Excel reads Sinhala names correctly
        w = csv.writer(resp)
        w.writerow(["Name", "Designation", "EPF no", "Bank", "Account no", "Gross", "EPF 8%", "Deductions", "Net", "EPF 12%", "ETF 3%", "Paid"])
        rs = lambda c: f"{c / 100:.2f}"  # noqa: E731
        for s in run.payslips.all():
            w.writerow([
                s.employee_name, s.designation, s.epf_no, s.bank_name, s.account_no, rs(s.gross_cents), rs(s.epf_employee_cents),
                rs(s.deductions_cents), rs(s.net_cents), rs(s.epf_employer_cents), rs(s.etf_cents), "yes" if s.paid_at else "",
            ])
        return resp


class PayslipViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = Payslip.objects.select_related("run", "company")
    serializer_class = PayslipSerializer
    permission_classes = [IsPayrollAdmin]

    def get_queryset(self):
        return super().get_queryset().filter(company=self.request.company)

    @action(detail=True, methods=["post"])
    def adjustments(self, request, pk=None):
        ser = AdjustmentSerializer(data=request.data.get("adjustments", []), many=True)
        ser.is_valid(raise_exception=True)
        with ServiceErrors():
            slip = services.set_adjustments(self.get_object(), ser.validated_data)
        return Response(self.get_serializer(slip).data)

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        method = request.data.get("method")
        if method not in ("bank_transfer", "cash", "cheque"):
            raise ValidationError({"method": _("Choose bank transfer, cash or cheque.")})
        with ServiceErrors():
            slip = services.mark_paid(self.get_object(), method=method, ref=str(request.data.get("ref", ""))[:100])
        return Response(self.get_serializer(slip).data)


class MyPayslipViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Any member's own finalized payslips (staff in the admin portal, drivers in theirs)."""

    serializer_class = PayslipSerializer
    permission_classes = [IsCompanyMember]
    pagination_class = None

    def get_queryset(self):
        return (
            Payslip.objects.filter(company=self.request.company, user=self.request.user, run__status=PayrollRun.Status.FINALIZED)
            .select_related("run", "company")
            .order_by("-run__year", "-run__month")
        )

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "own": True}
