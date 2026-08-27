from django.contrib import admin
from django.utils.html import format_html

from .models import CollisionPrediction, ConjunctionDataMessage, Report

RISK_COLOURS = {
    "CRITICAL": "#b91c1c",
    "HIGH": "#ea580c",
    "MEDIUM": "#ca8a04",
    "LOW": "#2563eb",
    "NONE": "#4b5563",
}


@admin.register(ConjunctionDataMessage)
class CdmAdmin(admin.ModelAdmin):
    list_display = (
        "message_id",
        "tca",
        "primary_label",
        "secondary_label",
        "miss_distance_km_display",
        "source",
        "created_at",
    )
    list_filter = ("source", "sat1_object_type", "sat2_object_type", "originator")
    search_fields = (
        "message_id",
        "sat1_object_name",
        "sat2_object_name",
        "sat1_object_designator",
        "sat2_object_designator",
    )
    date_hierarchy = "tca"
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Primary")
    def primary_label(self, obj):
        return obj.sat1_object_name or obj.sat1_object_designator or "OBJECT1"

    @admin.display(description="Secondary")
    def secondary_label(self, obj):
        return obj.sat2_object_name or obj.sat2_object_designator or "OBJECT2"

    @admin.display(description="Miss (km)", ordering="miss_distance")
    def miss_distance_km_display(self, obj):
        return f"{obj.miss_distance_km:.3f}"


@admin.register(CollisionPrediction)
class PredictionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "cdm",
        "risk_badge",
        "probability_display",
        "recommended_action",
        "method",
        "created_at",
    )
    list_filter = ("risk_level", "method", "recommended_action", "orbital_regime")
    search_fields = ("cdm__message_id", "cdm__sat1_object_name", "cdm__sat2_object_name")
    readonly_fields = ("created_at", "features", "encounter_plane")
    date_hierarchy = "created_at"

    @admin.display(description="Risk", ordering="risk_level")
    def risk_badge(self, obj):
        colour = RISK_COLOURS.get(obj.risk_level, "#4b5563")
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 8px;border-radius:10px;'
            'font-size:11px;font-weight:600">{}</span>',
            colour,
            obj.risk_level,
        )

    @admin.display(description="Pc", ordering="probability")
    def probability_display(self, obj):
        return f"{obj.probability:.3e}"


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "status", "is_shared", "updated_at")
    list_filter = ("status", "is_shared")
    search_fields = ("title", "summary", "owner__email")
    filter_horizontal = ("predictions",)
