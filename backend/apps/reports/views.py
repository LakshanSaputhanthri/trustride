import csv

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import ADMIN_ROLES, has_company_role
from apps.fleet.models import PartnerOwner

from . import services


class _Report(APIView):
    permission_classes = [has_company_role(*ADMIN_ROLES)]

    def month(self, request):
        return services.parse_month(request.query_params.get("month"), timezone.localdate())


class OverviewView(_Report):
    def get(self, request):
        return Response(services.overview(request.company, *self.month(request)))


class DashboardView(_Report):
    def get(self, request):
        return Response(services.dashboard(request.company, *self.month(request)))


class PayoutsView(_Report):
    def get(self, request):
        return Response(services.payouts(request.company, *self.month(request)))


class PartnerDetailView(_Report):
    def get(self, request, pk):
        owner = get_object_or_404(PartnerOwner.objects.for_company(request.company), pk=pk)
        return Response(services.partner_detail(request.company, owner, *self.month(request)))


class VehiclesView(_Report):
    def get(self, request):
        return Response(services.vehicles(request.company, *self.month(request)))


class PartnersView(_Report):
    def get(self, request):
        y, m = self.month(request)
        data = services.partner_payouts(request.company, y, m)
        if request.query_params.get("download") != "csv":
            return Response(data)
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="partner-payouts-{y}-{m:02d}.csv"'
        resp.write("﻿")
        w = csv.writer(resp)
        w.writerow(["Owner", "Bank", "Account no", "Vehicle", "Trips", "Days rented", "Earned", "Terms", "Owner share"])
        for o in data["owners"]:
            for v in o["vehicles"]:
                w.writerow([
                    o["name"], o.get("bank_name", ""), o.get("bank_account_no", ""), v["registration_no"], v["trips"],
                    v["days_rented"], f"{v['earned_cents'] / 100:.2f}", v["terms"], f"{v['owner_share_cents'] / 100:.2f}",
                ])
            w.writerow([o["name"], "", "", "TOTAL", "", "", "", "", f"{o['payable_cents'] / 100:.2f}"])
        return resp
