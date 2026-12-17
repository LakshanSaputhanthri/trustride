from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("billing/invoices", views.InvoiceViewSet, basename="invoice")
urlpatterns = [path("billing/summary/", views.BillingSummaryView.as_view()), *router.urls]
