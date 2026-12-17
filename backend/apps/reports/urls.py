from django.urls import path

from . import views

urlpatterns = [
    path("reports/overview/", views.OverviewView.as_view()),
    path("reports/vehicles/", views.VehiclesView.as_view()),
    path("reports/partners/", views.PartnersView.as_view()),
]
