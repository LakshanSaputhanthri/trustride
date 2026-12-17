from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import Review


@admin.register(Review)
class ReviewAdmin(ModelAdmin):
    list_display = ["booking", "company", "rating", "status", "created_at"]
    list_filter = ["company", "rating", "status"]
    readonly_fields = ["booking", "customer", "rating", "comment"]
