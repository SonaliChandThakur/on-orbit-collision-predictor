"""CDM serialization.

The interesting part is :meth:`CdmSerializer.to_internal_value`. Providers send
CCSDS payloads with uppercase keys, numbers encoded as strings, and occasionally
different spellings for the velocity components, so keys are normalised before
validation and anything unrecognised is stashed in ``extra_fields`` rather than
dropped.
"""

from __future__ import annotations

import uuid

from rest_framework import serializers

from ..models import ConjunctionDataMessage

#: Spellings seen in the wild that differ from our field names.
CDM_KEY_ALIASES = {
    "time_of_closest_approach": "tca",
    "ccsds_cdm_version": "ccsds_cdm_vers",
    "sat1_intl_designator": "sat1_international_designator",
    "sat2_intl_designator": "sat2_international_designator",
    "sat1_operator_org": "sat1_operator_organization",
    "sat2_operator_org": "sat2_operator_organization",
    "sat1_xdot": "sat1_x_dot",
    "sat1_ydot": "sat1_y_dot",
    "sat1_zdot": "sat1_z_dot",
    "sat2_xdot": "sat2_x_dot",
    "sat2_ydot": "sat2_y_dot",
    "sat2_zdot": "sat2_z_dot",
    "sat1_hard_body_radius": "sat1_radius",
    "sat2_hard_body_radius": "sat2_radius",
}

#: Header/state keys that must be present for the engine to run at all.
REQUIRED_CDM_KEYS = (
    "tca",
    "miss_distance",
    "sat1_x",
    "sat1_y",
    "sat1_z",
    "sat1_x_dot",
    "sat1_y_dot",
    "sat1_z_dot",
    "sat2_x",
    "sat2_y",
    "sat2_z",
    "sat2_x_dot",
    "sat2_y_dot",
    "sat2_z_dot",
)


class CdmSerializer(serializers.ModelSerializer):
    miss_distance_km = serializers.FloatField(read_only=True)
    lead_time_days = serializers.FloatField(read_only=True)
    latest_prediction = serializers.SerializerMethodField()
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)

    class Meta:
        model = ConjunctionDataMessage
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at", "created_by", "source")

    def get_latest_prediction(self, obj) -> dict | None:
        prediction = obj.predictions.first()  # Ordering is -created_at.
        if prediction is None:
            return None
        return {
            "id": prediction.id,
            "probability": prediction.probability,
            "risk_level": prediction.risk_level,
            "recommended_action": prediction.recommended_action,
            "created_at": prediction.created_at,
        }

    def to_internal_value(self, data):
        """Accept CCSDS-style uppercase keys and preserve unknown fields."""
        if not isinstance(data, dict):
            raise serializers.ValidationError("Expected a JSON object describing one CDM.")

        writable = {name for name, field in self.fields.items() if not field.read_only}
        normalized: dict = {}
        extras: dict = {}

        for raw_key, value in data.items():
            key = str(raw_key).strip().lower()
            key = CDM_KEY_ALIASES.get(key, key)
            if key in writable:
                # Providers frequently send "" for fields they do not populate;
                # treat that as absent so numeric fields don't fail validation.
                if value == "" and key not in ("message_id",):
                    continue
                normalized[key] = value
            else:
                extras[str(raw_key)] = value

        if extras:
            merged = dict(normalized.get("extra_fields") or {})
            merged.update(extras)
            normalized["extra_fields"] = merged

        missing = [key for key in REQUIRED_CDM_KEYS if key not in normalized]
        if missing:
            raise serializers.ValidationError({key: "This field is required." for key in missing})

        if not normalized.get("message_id"):
            normalized["message_id"] = f"CDM-{uuid.uuid4().hex[:16].upper()}"

        return super().to_internal_value(normalized)

    def validate(self, attrs):
        for prefix in ("sat1", "sat2"):
            speed_keys = [f"{prefix}_{axis}_dot" for axis in ("x", "y", "z")]
            if all(abs(float(attrs.get(key) or 0.0)) < 1e-9 for key in speed_keys):
                raise serializers.ValidationError(
                    {f"{prefix}_x_dot": f"{prefix.upper()} has a zero velocity vector."}
                )
        if attrs.get("miss_distance") is not None and attrs["miss_distance"] < 0:
            raise serializers.ValidationError({"miss_distance": "Miss distance cannot be negative."})
        return attrs


class CdmListSerializer(serializers.ModelSerializer):
    """Trimmed representation for table views - the full CDM is ~50 fields."""

    miss_distance_km = serializers.FloatField(read_only=True)
    latest_risk_level = serializers.SerializerMethodField()
    latest_probability = serializers.SerializerMethodField()

    class Meta:
        model = ConjunctionDataMessage
        fields = (
            "id",
            "message_id",
            "creation_date",
            "originator",
            "tca",
            "miss_distance",
            "miss_distance_km",
            "relative_speed",
            "collision_probability",
            "sat1_object_designator",
            "sat1_object_name",
            "sat1_object_type",
            "sat2_object_designator",
            "sat2_object_name",
            "sat2_object_type",
            "latest_risk_level",
            "latest_probability",
            "created_at",
        )

    def get_latest_risk_level(self, obj) -> str | None:
        prediction = obj.predictions.first()
        return prediction.risk_level if prediction else None

    def get_latest_probability(self, obj) -> float | None:
        prediction = obj.predictions.first()
        return prediction.probability if prediction else None
