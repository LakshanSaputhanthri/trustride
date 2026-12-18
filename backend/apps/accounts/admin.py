from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from unfold.admin import ModelAdmin
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm

from .models import Customer, Membership, PhoneOTP, User


class PhoneUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("phone", "full_name", "email")


class PhoneUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User
        fields = "__all__"


@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):
    form = PhoneUserChangeForm
    add_form = PhoneUserCreationForm
    change_password_form = AdminPasswordChangeForm
    ordering = ["-created_at"]
    list_display = ["phone", "full_name", "email", "is_staff", "is_active", "created_at"]
    list_filter = ["is_staff", "is_active"]
    search_fields = ["phone", "full_name", "email"]
    fieldsets = (
        (None, {"fields": ("phone", "password")}),
        ("Portal login", {
            "fields": ("email",),
            "description": "Staff and drivers log into the admin and driver portals with this email and the "
            "password above. Give them a company role under Memberships.",
        }),
        ("Profile", {"fields": ("full_name", "preferred_language")}),
        ("Platform access", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "created_at")}),
    )
    readonly_fields = ["last_login", "created_at"]
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("phone", "full_name", "email", "password1", "password2"),
            "description": "The email and password are what staff and drivers use to log into their portal.",
        }),
    )


@admin.register(Membership)
class MembershipAdmin(ModelAdmin):
    list_display = ["user", "company", "role", "is_active"]
    list_filter = ["role", "is_active", "company"]
    search_fields = ["user__phone", "user__full_name", "user__email", "company__name"]
    autocomplete_fields = ["user", "company"]


@admin.register(Customer)
class CustomerAdmin(ModelAdmin):
    list_display = ["user", "full_name", "company", "is_blocked", "created_at"]
    list_filter = ["company", "is_blocked"]
    search_fields = ["user__phone", "full_name", "email", "nic_or_passport"]
    autocomplete_fields = ["user", "company"]


@admin.register(PhoneOTP)
class PhoneOTPAdmin(ModelAdmin):
    list_display = ["phone", "created_at", "expires_at", "attempts", "consumed_at"]
    search_fields = ["phone"]
    readonly_fields = ["phone", "code_hash", "created_at", "expires_at", "attempts", "consumed_at"]

    def has_add_permission(self, request):
        return False
