"""Saved collections of assessments with analyst commentary."""

from __future__ import annotations

from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import ActivityLog
from accounts.services import log_activity
from common.permissions import IsNotViewerOrReadOnly, IsOwnerOrAdmin

from ..models import Report
from ..serializers import PredictionSerializer, ReportListSerializer, ReportSerializer
from ..services import to_ccsds_dict


def visible_reports(user):
    """Reports a user may read: their own, anything shared, everything for admins."""
    queryset = Report.objects.select_related("owner").prefetch_related("predictions__cdm")
    if user.is_admin:
        return queryset
    return queryset.filter(Q(owner=user) | Q(is_shared=True)).distinct()


class ReportViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsNotViewerOrReadOnly, IsOwnerOrAdmin]
    search_fields = ("title", "summary", "notes")
    ordering_fields = ("updated_at", "created_at", "title")
    ordering = ("-updated_at",)
    filterset_fields = ("status", "is_shared")
    throttle_scope = None

    def get_queryset(self):
        return visible_reports(self.request.user)

    def get_serializer_class(self):
        return ReportListSerializer if self.action == "list" else ReportSerializer

    def perform_create(self, serializer):
        report = serializer.save()
        log_activity(
            self.request,
            ActivityLog.Action.REPORT_CREATED,
            f"Created report '{report.title}'",
            report_id=report.id,
        )

    def perform_update(self, serializer):
        report = serializer.save()
        log_activity(
            self.request,
            ActivityLog.Action.REPORT_UPDATED,
            f"Updated report '{report.title}'",
            report_id=report.id,
        )

    @extend_schema(
        responses={200: None},
        description="Self-contained JSON export of the report and every prediction it cites.",
    )
    @action(detail=True, methods=["get"])
    def export(self, request, pk=None):
        report = self.get_object()
        predictions = report.predictions.select_related("cdm")

        return Response(
            {
                "title": report.title,
                "summary": report.summary,
                "notes": report.notes,
                "status": report.status,
                "owner": report.owner.email,
                "generated_at": timezone.now(),
                "highest_risk": report.highest_risk_level(),
                "predictions": [
                    {
                        **PredictionSerializer(prediction).data,
                        "cdm": to_ccsds_dict(prediction.cdm),
                    }
                    for prediction in predictions
                ],
            }
        )
