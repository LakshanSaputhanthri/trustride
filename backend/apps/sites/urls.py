from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("site/highlights", views.SiteHighlightViewSet, basename="site-highlight")
router.register("site/faqs", views.SiteFaqViewSet, basename="site-faq")

urlpatterns = [path("site/", views.SiteSettingsView.as_view()), *router.urls]
public_urlpatterns = [path("site/", views.PublicSiteView.as_view())]
