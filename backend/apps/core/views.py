from rest_framework import viewsets
from rest_framework.exceptions import NotFound

from apps.accounts.permissions import IsCompanyMember


class TenantScopedViewSet(viewsets.ModelViewSet):
    """Base viewset for company data.

    - Requires a resolved company (X-Tenant header or subdomain) and that the user is
      an active member of it.
    - Every query is filtered to that company; creates are stamped with it, so a client
      can never read or write another company's rows.
    """

    permission_classes = [IsCompanyMember]

    def get_company(self):
        company = getattr(self.request, "company", None)
        if company is None:
            raise NotFound("Company not found.")
        return company

    def get_queryset(self):
        return super().get_queryset().for_company(self.get_company())

    def perform_create(self, serializer):
        serializer.save(company=self.get_company())
