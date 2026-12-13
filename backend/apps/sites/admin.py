from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import SiteFaq, SiteHighlight, SiteSettings


@admin.register(SiteSettings)
class SiteSettingsAdmin(ModelAdmin):
    list_display = ["company", "template", "brand_color", "updated_at"]
    list_filter = ["template"]
    search_fields = ["company__name", "company__slug"]


@admin.register(SiteHighlight)
class SiteHighlightAdmin(ModelAdmin):
    list_display = ["title_en", "company", "sort_order"]
    list_filter = ["company"]


@admin.register(SiteFaq)
class SiteFaqAdmin(ModelAdmin):
    list_display = ["question_en", "company", "sort_order"]
    list_filter = ["company"]
