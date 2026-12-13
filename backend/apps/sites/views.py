from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import ADMIN_ROLES, OFFICE_ROLES, has_company_role
from apps.core.views import TenantScopedViewSet

from .models import SiteFaq, SiteHighlight, SiteSettings
from .serializers import PublicSiteSerializer, SiteFaqSerializer, SiteHighlightSerializer, SiteSettingsSerializer


class PublicSiteView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        if request.company is None:
            raise NotFound("Company not found.")
        return Response(PublicSiteSerializer(request.company, context={"request": request}).data)


class SiteSettingsView(APIView):
    def get_permissions(self):
        roles = OFFICE_ROLES if self.request.method == "GET" else ADMIN_ROLES
        return [has_company_role(*roles)()]

    def get(self, request):
        site = SiteSettings.for_company(request.company)
        return Response(SiteSettingsSerializer(site, context={"request": request}).data)

    def patch(self, request):
        site = SiteSettings.for_company(request.company)
        ser = SiteSettingsSerializer(site, data=request.data, partial=True, context={"request": request})
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(SiteSettingsSerializer(site, context={"request": request}).data)


class SiteHighlightViewSet(TenantScopedViewSet):
    queryset = SiteHighlight.objects.all()
    serializer_class = SiteHighlightSerializer
    write_roles = ADMIN_ROLES
    pagination_class = None


class SiteFaqViewSet(TenantScopedViewSet):
    queryset = SiteFaq.objects.all()
    serializer_class = SiteFaqSerializer
    write_roles = ADMIN_ROLES
    pagination_class = None
