from django.db.models import Avg, Count
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import ADMIN_ROLES, OFFICE_ROLES, has_company_role
from apps.core.views import ServiceErrors

from . import services
from .models import FeedbackSettings, Review
from .serializers import FeedbackSettingsSerializer, PublicReviewSerializer, ReviewSerializer


class ReviewViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Office: read all reviews; owners/managers publish, hide and reply."""

    serializer_class = ReviewSerializer
    filterset_fields = ["status", "rating"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        roles = OFFICE_ROLES if self.request.method in ("GET", "HEAD", "OPTIONS") else ADMIN_ROLES
        return [has_company_role(*roles)()]

    def get_queryset(self):
        return Review.objects.for_company(self.request.company).select_related("customer__user", "booking__vehicle")

    @action(detail=False, methods=["get"])
    def summary(self, request):
        qs = self.get_queryset()
        agg = qs.aggregate(avg=Avg("rating"), count=Count("id"))
        by = dict(qs.values_list("rating").annotate(n=Count("id")))
        return Response(
            {
                "average": round(agg["avg"], 2) if agg["avg"] else None,
                "count": agg["count"],
                "by_rating": {str(i): by.get(i, 0) for i in range(1, 6)},
                "pending": qs.filter(status=Review.Status.PENDING).count(),
            }
        )

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        with ServiceErrors():
            review = services.set_status(self.get_object(), Review.Status.PUBLISHED)
        return Response(self.get_serializer(review).data)

    @action(detail=True, methods=["post"])
    def hide(self, request, pk=None):
        review = services.set_status(self.get_object(), Review.Status.HIDDEN)
        return Response(self.get_serializer(review).data)


class FeedbackSettingsView(APIView):
    permission_classes = [has_company_role(*ADMIN_ROLES)]

    def get(self, request):
        return Response(FeedbackSettingsSerializer(FeedbackSettings.for_company(request.company)).data)

    def patch(self, request):
        ser = FeedbackSettingsSerializer(FeedbackSettings.for_company(request.company), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)


class PublicReviewsView(APIView):
    """Published (positive) reviews for the company website."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        if request.company is None:
            raise NotFound("Company not found.")
        qs = Review.objects.for_company(request.company).filter(status=Review.Status.PUBLISHED, rating__gte=4)
        agg = qs.aggregate(avg=Avg("rating"), count=Count("id"))
        items = qs.select_related("booking__vehicle").order_by("-rating", "-created_at")[:12]
        return Response(
            {
                "average": round(agg["avg"], 1) if agg["avg"] else None,
                "count": agg["count"],
                "results": PublicReviewSerializer(items, many=True).data,
            }
        )
