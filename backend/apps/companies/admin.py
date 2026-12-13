from django.contrib import admin
from unfold.admin import ModelAdmin, TabularInline

from apps.accounts.models import Membership

from .models import Company


class MembershipInline(TabularInline):
    model = Membership
    extra = 0
    autocomplete_fields = ["user"]
    fields = ["user", "role", "is_active"]


@admin.register(Company)
class CompanyAdmin(ModelAdmin):
    list_display = ["name", "slug", "status", "phone", "created_at"]
    list_filter = ["status"]
    search_fields = ["name", "slug", "phone", "email"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [MembershipInline]
