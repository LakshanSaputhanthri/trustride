from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=True)
router.register("vehicles", views.VehicleViewSet, basename="vehicle")
router.register("partners", views.PartnerOwnerViewSet, basename="partner")
router.register("agreements", views.PartnerAgreementViewSet, basename="agreement")
router.register("documents", views.VehicleDocumentViewSet, basename="document")
router.register("services", views.ServiceRecordViewSet, basename="service")
router.register("odometer", views.OdometerReadingViewSet, basename="odometer")

urlpatterns = [path("summary/", views.FleetSummaryView.as_view()), *router.urls]

public_router = SimpleRouter(trailing_slash=True)
public_router.register("vehicles", views.PublicVehicleViewSet, basename="public-vehicle")
public_urlpatterns = public_router.urls
