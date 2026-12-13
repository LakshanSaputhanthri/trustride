"""Phone number normalisation. All phones are stored in E.164 form, e.g. +94771234567."""

import phonenumbers
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


def normalize_phone(raw: str) -> str:
    """Accept local (0771234567) or international input and return E.164.

    Raises ValidationError for anything that is not a valid mobile/fixed number.
    """
    try:
        parsed = phonenumbers.parse(str(raw).strip(), settings.DEFAULT_PHONE_REGION)
    except phonenumbers.NumberParseException as exc:
        raise ValidationError(_("Enter a valid phone number.")) from exc
    if not phonenumbers.is_valid_number(parsed):
        raise ValidationError(_("Enter a valid phone number."))
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
