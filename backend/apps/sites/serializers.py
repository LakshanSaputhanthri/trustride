from django.db import transaction
from rest_framework import serializers

from apps.accounts.serializers import PhoneField
from apps.companies.models import Company
from apps.core.serializers import TenantModelSerializer
from apps.fleet.serializers import IMAGE_EXTENSIONS, check_upload

from .models import SiteFaq, SiteHighlight, SiteSettings

TEXT_FIELDS = [
    "hero_title_en", "hero_title_si", "hero_subtitle_en", "hero_subtitle_si", "about_en", "about_si",
    "opening_hours_en", "opening_hours_si", "meta_description_en", "meta_description_si",
]


def image_url(request, field):
    if not field:
        return None
    return request.build_absolute_uri(field.url) if request else field.url


class SiteSettingsSerializer(serializers.ModelSerializer):
    """Admin view. Company contact details are edited here too."""

    logo = serializers.ImageField(required=False, allow_null=True, write_only=True)
    hero_image = serializers.ImageField(required=False, allow_null=True, write_only=True)
    logo_url = serializers.SerializerMethodField()
    hero_image_url = serializers.SerializerMethodField()
    whatsapp = PhoneField(required=False, allow_blank=True)
    company_phone = serializers.CharField(source="company.phone", required=False, allow_blank=True, max_length=20)
    company_email = serializers.EmailField(source="company.email", required=False, allow_blank=True)
    company_address = serializers.CharField(source="company.address", required=False, allow_blank=True)
    default_language = serializers.ChoiceField(source="company.default_language", choices=["en", "si"], required=False)

    class Meta:
        model = SiteSettings
        fields = [
            "template", "brand_color", "logo", "hero_image", "logo_url", "hero_image_url", *TEXT_FIELDS,
            "whatsapp", "facebook_url", "instagram_url", "map_url",
            "company_phone", "company_email", "company_address", "default_language",
        ]

    def validate_logo(self, value):
        return check_upload(value, IMAGE_EXTENSIONS)

    def validate_hero_image(self, value):
        return check_upload(value, IMAGE_EXTENSIONS)

    def get_logo_url(self, obj):
        return image_url(self.context.get("request"), obj.logo)

    def get_hero_image_url(self, obj):
        return image_url(self.context.get("request"), obj.hero_image)

    @transaction.atomic
    def update(self, instance, validated_data):
        company_data = validated_data.pop("company", {})
        if company_data:
            for key, value in company_data.items():
                setattr(instance.company, key, value)
            instance.company.save(update_fields=[*company_data.keys(), "updated_at"])
        old_files = {}
        for name in ("logo", "hero_image"):
            if name in validated_data:
                old_files[name] = getattr(instance, name)
                if validated_data[name] is None:
                    validated_data[name] = ""
        # Write only the fields in this request, so two requests at once (e.g. logo and
        # photo uploads) don't overwrite each other's changes with stale values.
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save(update_fields=[*validated_data.keys(), "updated_at"])
        # Remove replaced or cleared images from storage once the change is saved.
        for name, old in old_files.items():
            if old and old.name != getattr(instance, name).name:
                storage, path = old.storage, old.name
                transaction.on_commit(lambda s=storage, p=path: s.delete(p))
        return instance


class SiteHighlightSerializer(TenantModelSerializer):
    class Meta:
        model = SiteHighlight
        fields = ["id", "icon", "title_en", "title_si", "text_en", "text_si", "sort_order"]


class SiteFaqSerializer(TenantModelSerializer):
    class Meta:
        model = SiteFaq
        fields = ["id", "question_en", "question_si", "answer_en", "answer_si", "sort_order"]


class PublicSiteSerializer(serializers.Serializer):
    """Everything a company website needs to render its shell and home page."""

    def to_representation(self, company: Company):
        request = self.context.get("request")
        site = SiteSettings.for_company(company)
        data = {
            "company": {
                "name": company.name,
                "slug": company.slug,
                "phone": company.phone,
                "email": company.email,
                "address": company.address,
                "default_language": company.default_language,
            },
            "template": site.template,
            "brand_color": site.brand_color,
            "logo_url": image_url(request, site.logo),
            "hero_image_url": image_url(request, site.hero_image),
            "whatsapp": site.whatsapp,
            "facebook_url": site.facebook_url,
            "instagram_url": site.instagram_url,
            "map_url": site.map_url,
            "highlights": SiteHighlightSerializer(company.company_sites_sitehighlight_set.all(), many=True).data,
            "faqs": SiteFaqSerializer(company.company_sites_sitefaq_set.all(), many=True).data,
        }
        data.update({f: getattr(site, f) for f in TEXT_FIELDS})
        return data
