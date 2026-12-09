from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser, Record, SyncRun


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


@admin.register(SyncRun)
class SyncRunAdmin(admin.ModelAdmin[SyncRun]):
    list_display = ["dataset", "source", "status", "started_at", "created", "updated", "rejected"]
    list_filter = ["dataset", "source", "status"]
    readonly_fields = [f.name for f in SyncRun._meta.fields]
