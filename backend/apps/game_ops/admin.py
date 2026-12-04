from django.contrib import admin

from .models import (
    GameConfigTemplate,
    GameProject,
    GameZone,
    GameZoneSyncRecord,
)


@admin.register(GameProject)
class GameProjectAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "owner", "environment", "updated_at")
    search_fields = ("code", "name", "owner")


@admin.register(GameZone)
class GameZoneAdmin(admin.ModelAdmin):
    list_display = ("zone_id", "name", "project", "game_status", "health_status")
    list_filter = ("game_status", "source", "health_status")
    search_fields = ("zone_id", "name", "project__code")


@admin.register(GameConfigTemplate)
class GameConfigTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "file_type", "updated_at")
    list_filter = ("file_type",)
    search_fields = ("name", "code")


@admin.register(GameZoneSyncRecord)
class GameZoneSyncRecordAdmin(admin.ModelAdmin):
    list_display = ("project", "status", "started_at", "total", "updated", "failed")
