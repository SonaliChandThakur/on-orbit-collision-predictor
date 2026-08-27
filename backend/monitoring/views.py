"""Health, model status, and admin system metrics."""

from __future__ import annotations

import logging

from django.db import connection
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.middleware import request_stats
from common.permissions import IsAdminRole
from conjunctions.services import get_risk_model, system_metrics

logger = logging.getLogger(__name__)


class HealthView(APIView):
    """Liveness probe: process, database, and model availability."""

    permission_classes = [AllowAny]
    throttle_scope = None

    @extend_schema(responses={200: None})
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            database = "ok"
        except Exception:  # pragma: no cover - only on a genuinely broken DB
            logger.exception("Health check could not reach the database.")
            database = "unavailable"

        model = get_risk_model()
        healthy = database == "ok"

        return Response(
            {
                "status": "ok" if healthy else "degraded",
                "time": timezone.now(),
                "database": database,
                "model_available": model.available,
                "model_version": model.version,
            },
            status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class ModelInfoView(APIView):
    """Training report for the deployed model - the honest metrics, not a badge."""

    permission_classes = [IsAuthenticated]
    throttle_scope = None

    @extend_schema(responses={200: None})
    def get(self, request):
        model = get_risk_model()
        return Response(
            {"available": model.available, "version": model.version, "metadata": model.metadata}
        )


class AdminMetricsView(APIView):
    """Aggregate system state for the admin console."""

    permission_classes = [IsAuthenticated, IsAdminRole]
    throttle_scope = None

    @extend_schema(responses={200: None})
    def get(self, request):
        model = get_risk_model()
        return Response(
            {
                "generated_at": timezone.now(),
                **system_metrics(),
                "api": request_stats(),
                "model": {
                    "available": model.available,
                    "version": model.version,
                    "metadata": model.metadata,
                },
            }
        )
