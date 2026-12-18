from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.core'

    def ready(self):
        # Django ships no language info for Sinhala; the admin's language switcher needs it.
        from django.conf.locale import LANG_INFO

        LANG_INFO.setdefault("si", {"bidi": False, "code": "si", "name": "Sinhala", "name_local": "සිංහල"})
