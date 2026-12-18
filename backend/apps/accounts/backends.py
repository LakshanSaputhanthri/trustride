from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import ValidationError

from apps.core.phone import normalize_phone


class PhoneBackend(ModelBackend):
    """Phone + password login that also accepts the local form (0771234567).

    Phones are stored as +94..., so the Django admin (/super/) login needs this.
    With DEBUG on, DEV_SUPERADMIN_LOGIN ("superadmin") stands for DEV_SUPERADMIN_PHONE."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username and settings.DEV_SUPERADMIN_LOGIN and username.strip() == settings.DEV_SUPERADMIN_LOGIN:
            username = settings.DEV_SUPERADMIN_PHONE
        if username:
            try:
                username = normalize_phone(username)
            except ValidationError:
                pass  # fail as an unknown user
        return super().authenticate(request, username=username, password=password, **kwargs)
