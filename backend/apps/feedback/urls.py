from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("reviews", views.ReviewViewSet, basename="review")
urlpatterns = [path("feedback-settings/", views.FeedbackSettingsView.as_view()), *router.urls]
public_urlpatterns = [path("reviews/", views.PublicReviewsView.as_view())]
