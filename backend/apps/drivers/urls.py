from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

office = SimpleRouter()
office.register("drivers", views.DriverViewSet, basename="driver")
office.register("driver-leaves", views.DriverLeaveViewSet, basename="driver-leave")
urlpatterns = office.urls

portal = SimpleRouter()
portal.register("trips", views.DriverTripViewSet, basename="driver-trip")
portal.register("leaves", views.OwnLeaveViewSet, basename="driver-own-leave")
driver_urlpatterns = [path("me/", views.DriverMeView.as_view()), *portal.urls]
