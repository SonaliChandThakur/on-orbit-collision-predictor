"""Everything the landing dashboard needs, in one round trip."""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Count
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import CollisionPrediction, ConjunctionDataMessage
from ..serializers import CdmListSerializer, PredictionSerializer
from .reports import visible_reports

DEFAULT_WINDOW_DAYS = 7
MAX_WINDOW_DAYS = 90
UPCOMING_LIMIT = 50
RECENT_LIMIT = 15


class DashboardView(APIView):
    """Aggregated overview: totals, risk mix, timeline, and the next approaches."""

    permission_classes = [IsAuthenticated]
    throttle_scope = None

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "days",
                int,
                description=f"Look-ahead window for upcoming conjunctions (default {DEFAULT_WINDOW_DAYS}).",
            )
        ],
        responses={200: None},
    )
    def get(self, request):
        days = self._window_days(request)
        now = timezone.now()
        horizon = now + timedelta(days=days)

        upcoming = (
            ConjunctionDataMessage.objects.filter(tca__gte=now, tca__lte=horizon)
            .prefetch_related("predictions")
            .order_by("tca")[:UPCOMING_LIMIT]
        )
        recent = CollisionPrediction.objects.select_related("cdm").order_by("-created_at")[
            :RECENT_LIMIT
        ]

        risk_breakdown = dict(
            CollisionPrediction.objects.filter(created_at__gte=now - timedelta(days=30))
            .values_list("risk_level")
            .annotate(total=Count("id"))
            .values_list("risk_level", "total")
        )

        return Response(
            {
                "generated_at": now,
                "window_days": days,
                "totals": {
                    "cdms": ConjunctionDataMessage.objects.count(),
                    "predictions": CollisionPrediction.objects.count(),
                    "reports": visible_reports(request.user).distinct().count(),
                    "upcoming_conjunctions": ConjunctionDataMessage.objects.filter(
                        tca__gte=now, tca__lte=horizon
                    ).count(),
                },
                "risk_breakdown": risk_breakdown,
                "timeline": self._timeline(now, days),
                "upcoming": CdmListSerializer(upcoming, many=True).data,
                "recent_predictions": PredictionSerializer(recent, many=True).data,
            }
        )

    @staticmethod
    def _window_days(request) -> int:
        try:
            requested = int(request.query_params.get("days", DEFAULT_WINDOW_DAYS))
        except (TypeError, ValueError):
            return DEFAULT_WINDOW_DAYS
        return max(1, min(requested, MAX_WINDOW_DAYS))

    @staticmethod
    def _timeline(now, days: int) -> list[dict]:
        """Daily conjunction counts across the window, for the timeline chart."""
        timeline = []
        for offset in range(days):
            start = (now + timedelta(days=offset)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            timeline.append(
                {
                    "date": start.date().isoformat(),
                    "conjunctions": ConjunctionDataMessage.objects.filter(
                        tca__gte=start, tca__lt=start + timedelta(days=1)
                    ).count(),
                }
            )
        return timeline
