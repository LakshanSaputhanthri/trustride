from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Company


class PublicCompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ["name", "slug", "phone", "email", "address", "default_language"]


class CurrentCompanyView(APIView):
    """Public info for the company resolved from the request (used by company websites)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        if request.company is None:
            if getattr(request, "tenant", None) is not None:
                # Suspended: the website shows "temporarily unavailable", not "doesn't exist".
                return Response({"detail": "Company not found.", "suspended": True}, status=404)
            raise NotFound("Company not found.")
        return Response(PublicCompanySerializer(request.company).data)
