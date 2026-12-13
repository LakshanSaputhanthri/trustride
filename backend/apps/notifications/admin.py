from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(ModelAdmin):
    list_display = ["title", "recipient", "company", "level", "kind", "created_at", "read_at"]
    list_filter = ["level", "kind", "company"]
    search_fields = ["title", "recipient__phone"]
    readonly_fields = [f.name for f in Notification._meta.fields]

    def has_add_permission(self, request):
        return False
