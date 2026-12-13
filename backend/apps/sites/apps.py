from django.apps import AppConfig


class SitesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.sites"
    label = "company_sites"  # "sites" would clash with django.contrib.sites
    verbose_name = "Company websites"
