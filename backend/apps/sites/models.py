"""Company website content. Each company picks a template and fills in its own text,
images, colours and contact details from the admin portal."""

from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TenantScopedModel, TimeStampedModel
from apps.core.uploads import public_upload

hex_color = RegexValidator(r"^#[0-9a-fA-F]{6}$", _("Use a colour like #0f766e."))


class SiteSettings(TimeStampedModel):
    class Template(models.TextChoices):
        CLASSIC = "classic", _("Classic: full-width photo with the headline on top")
        SPLIT = "split", _("Split: headline beside the photo")
        MINIMAL = "minimal", _("Minimal: text first, no large photo")

    company = models.OneToOneField("companies.Company", on_delete=models.CASCADE, related_name="site")
    template = models.CharField(max_length=20, choices=Template.choices, default=Template.CLASSIC)
    brand_color = models.CharField(max_length=7, default="#0f766e", validators=[hex_color])

    logo = models.ImageField(upload_to=public_upload("site"), blank=True)
    hero_image = models.ImageField(upload_to=public_upload("site"), blank=True)

    hero_title_en = models.CharField(max_length=120, blank=True)
    hero_title_si = models.CharField(max_length=120, blank=True)
    hero_subtitle_en = models.CharField(max_length=250, blank=True)
    hero_subtitle_si = models.CharField(max_length=250, blank=True)
    about_en = models.TextField(blank=True)
    about_si = models.TextField(blank=True)
    opening_hours_en = models.CharField(max_length=200, blank=True)
    opening_hours_si = models.CharField(max_length=200, blank=True)
    meta_description_en = models.CharField(max_length=160, blank=True)
    meta_description_si = models.CharField(max_length=160, blank=True)

    whatsapp = models.CharField(max_length=20, blank=True, help_text=_("E.164, e.g. +94771234567"))
    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    map_url = models.URLField(blank=True, help_text=_("Google Maps link to the office"))

    class Meta:
        verbose_name = _("website settings")
        verbose_name_plural = _("website settings")

    def __str__(self):
        return f"Website of {self.company}"

    @classmethod
    def for_company(cls, company):
        obj, _ = cls.objects.get_or_create(company=company)
        return obj


class SiteHighlight(TenantScopedModel):
    """'Why choose us' items."""

    class Icon(models.TextChoices):
        SHIELD = "shield", _("Shield")
        CLOCK = "clock", _("Clock")
        CAR = "car", _("Car")
        DRIVER = "driver", _("Driver")
        MONEY = "money", _("Money")
        MAP = "map", _("Map")
        STAR = "star", _("Star")
        PHONE = "phone", _("Phone")

    icon = models.CharField(max_length=20, choices=Icon.choices, default=Icon.STAR)
    title_en = models.CharField(max_length=80)
    title_si = models.CharField(max_length=80, blank=True)
    text_en = models.CharField(max_length=250, blank=True)
    text_si = models.CharField(max_length=250, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]


class SiteFaq(TenantScopedModel):
    question_en = models.CharField(max_length=200)
    question_si = models.CharField(max_length=200, blank=True)
    answer_en = models.TextField()
    answer_si = models.TextField(blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        verbose_name = "FAQ"
