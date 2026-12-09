from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser, Record


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin[CustomUser]):
    list_display = ["email", "username", "role", "is_active", "is_staff"]
    list_filter = ["role", "is_active", "is_staff"]
    fieldsets = (*(UserAdmin.fieldsets or ()), ("Role", {"fields": ["role"]}))
    add_fieldsets = (*UserAdmin.add_fieldsets, ("Role", {"fields": ["email", "role"]}))


@admin.register(Record)
class RecordAdmin(admin.ModelAdmin[Record]):
    list_display = ["record_id", "dataset", "source", "updated_at"]
    list_filter = ["dataset", "source"]
    search_fields = ["record_id"]
