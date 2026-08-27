"""Serializers for saved analyst reports."""

from __future__ import annotations

from django.db import transaction
from rest_framework import serializers

from ..models import CollisionPrediction, Report
from .prediction import PredictionSerializer


class ReportSerializer(serializers.ModelSerializer):
    owner_email = serializers.EmailField(source="owner.email", read_only=True)
    prediction_count = serializers.IntegerField(source="predictions.count", read_only=True)
    highest_risk = serializers.CharField(source="highest_risk_level", read_only=True)
    predictions = PredictionSerializer(many=True, read_only=True)
    prediction_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        write_only=True,
        required=False,
        queryset=CollisionPrediction.objects.all(),
        source="predictions",
    )

    class Meta:
        model = Report
        fields = (
            "id",
            "title",
            "summary",
            "notes",
            "status",
            "is_shared",
            "owner",
            "owner_email",
            "predictions",
            "prediction_ids",
            "prediction_count",
            "highest_risk",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "owner", "created_at", "updated_at")

    @transaction.atomic
    def create(self, validated_data):
        predictions = validated_data.pop("predictions", [])
        report = Report.objects.create(owner=self.context["request"].user, **validated_data)
        if predictions:
            report.predictions.set(predictions)
        return report

    @transaction.atomic
    def update(self, instance, validated_data):
        predictions = validated_data.pop("predictions", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        if predictions is not None:
            instance.predictions.set(predictions)
        return instance


class ReportListSerializer(ReportSerializer):
    """Report index without the (potentially large) nested prediction payload."""

    class Meta(ReportSerializer.Meta):
        fields = (
            "id",
            "title",
            "summary",
            "status",
            "is_shared",
            "owner_email",
            "prediction_count",
            "highest_risk",
            "created_at",
            "updated_at",
        )
