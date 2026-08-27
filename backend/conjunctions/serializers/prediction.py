"""Serializers for stored assessments and for the two ways of requesting one."""

from __future__ import annotations

from rest_framework import serializers

from ..models import CollisionPrediction, ConjunctionDataMessage


class PredictionSerializer(serializers.ModelSerializer):
    cdm_message_id = serializers.CharField(source="cdm.message_id", read_only=True)
    primary_name = serializers.CharField(source="cdm.sat1_object_name", read_only=True)
    secondary_name = serializers.CharField(source="cdm.sat2_object_name", read_only=True)
    tca = serializers.DateTimeField(source="cdm.tca", read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)
    is_actionable = serializers.BooleanField(read_only=True)

    class Meta:
        model = CollisionPrediction
        fields = "__all__"


class PredictionRequestSerializer(serializers.Serializer):
    """Run the engine against a stored CDM."""

    cdm = serializers.PrimaryKeyRelatedField(queryset=ConjunctionDataMessage.objects.all())
    monte_carlo_samples = serializers.IntegerField(
        required=False, min_value=1_000, max_value=2_000_000
    )
    hard_body_radius_m = serializers.FloatField(required=False, min_value=0.0, max_value=1_000.0)
    save = serializers.BooleanField(default=True)


class StateVectorSerializer(serializers.Serializer):
    """One object's state for an ad-hoc, CDM-free assessment."""

    object_name = serializers.CharField(required=False, allow_blank=True, default="")
    object_type = serializers.ChoiceField(
        choices=["PAYLOAD", "ROCKET BODY", "DEBRIS", "UNKNOWN", "OTHER"],
        required=False,
        default="UNKNOWN",
    )
    maneuverable = serializers.BooleanField(required=False, default=False)
    radius_m = serializers.FloatField(
        required=False, min_value=0.0, max_value=500.0, default=None, allow_null=True
    )

    position_km = serializers.ListField(child=serializers.FloatField(), min_length=3, max_length=3)
    velocity_km_s = serializers.ListField(child=serializers.FloatField(), min_length=3, max_length=3)

    # RTN covariance, m^2. Optional - a documented pessimistic default is used
    # when omitted.
    cr_r = serializers.FloatField(required=False, allow_null=True, default=None)
    ct_r = serializers.FloatField(required=False, allow_null=True, default=None)
    ct_t = serializers.FloatField(required=False, allow_null=True, default=None)
    cn_r = serializers.FloatField(required=False, allow_null=True, default=None)
    cn_t = serializers.FloatField(required=False, allow_null=True, default=None)
    cn_n = serializers.FloatField(required=False, allow_null=True, default=None)

    def validate_velocity_km_s(self, value):
        if all(abs(component) < 1e-9 for component in value):
            raise serializers.ValidationError("Velocity vector cannot be zero.")
        return value


class AdhocPredictionSerializer(serializers.Serializer):
    """Assess a conjunction without persisting a CDM first."""

    primary = StateVectorSerializer()
    secondary = StateVectorSerializer()
    tca = serializers.DateTimeField()
    reference_epoch = serializers.DateTimeField(required=False, allow_null=True)
    monte_carlo_samples = serializers.IntegerField(
        required=False, min_value=1_000, max_value=2_000_000
    )
    hard_body_radius_m = serializers.FloatField(required=False, min_value=0.0, max_value=1_000.0)
