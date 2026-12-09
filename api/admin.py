from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin[CustomUser]):
    list_display = ["email", "username", "role", "is_active", "is_staff"]
    list_filter = ["role", "is_active", "is_staff"]
    fieldsets = (*(UserAdmin.fieldsets or ()), ("Role", {"fields": ["role"]}))
    add_fieldsets = (*UserAdmin.add_fieldsets, ("Role", {"fields": ["email", "role"]}))
