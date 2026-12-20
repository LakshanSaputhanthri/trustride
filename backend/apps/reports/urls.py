from django.urls import path

from . import views

urlpatterns = [
    path("reports/overview/", views.OverviewView.as_view()),
    path("reports/dashboard/", views.DashboardView.as_view()),
    path("reports/payouts/", views.PayoutsView.as_view()),
    path("reports/vehicles/", views.VehiclesView.as_view()),
    path("reports/partners/", views.PartnersView.as_view()),
    path("reports/partners/<int:pk>/", views.PartnerDetailView.as_view()),
]
