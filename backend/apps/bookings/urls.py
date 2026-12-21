from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

admin_router = SimpleRouter()
admin_router.register("bookings", views.AdminBookingViewSet, basename="booking")

customer_router = SimpleRouter()
customer_router.register("bookings", views.CustomerBookingViewSet, basename="my-booking")

guest_router = SimpleRouter()
guest_router.register("bookings", views.GuestBookingViewSet, basename="guest-booking")

admin_urlpatterns = [
    path("bookings/drivers/", views.DriversView.as_view()),
    path("booking-settings/", views.BookingSettingsView.as_view()),
    *admin_router.urls,
]
customer_urlpatterns = [path("profile/", views.CustomerProfileView.as_view()), *customer_router.urls]
public_urlpatterns = [
    path("quote/", views.QuoteView.as_view()),
    path("booking-settings/", views.PublicBookingSettingsView.as_view()),
    path("vehicles/<int:vehicle_id>/busy/", views.VehicleBusyView.as_view()),
    *guest_router.urls,
]
