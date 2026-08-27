"""Browse stored assessments and run new ones."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import ActivityLog
from accounts.services import log_activity
from common.permissions import IsNotViewerOrReadOnly
from engine import orbit_tracks

from ..filters import PredictionFilter
from ..models import CollisionPrediction
from ..serializers import (
    AdhocPredictionSerializer,
    PredictionRequestSerializer,
    PredictionSerializer,
)
from ..services import (
    cdm_to_conjunction,
    payload_to_conjunction,
    persist_prediction,
    run_assessment,
)


class PredictionViewSet(viewsets.ReadOnlyModelViewSet):
    """Browse stored predictions; create new ones via ``POST /api/predictions/run/``."""

    serializer_class = PredictionSerializer
    permission_classes = [IsAuthenticated]
    filterset_class = PredictionFilter
    throttle_scope = None
    search_fields = ("cdm__message_id", "cdm__sat1_object_name", "cdm__sat2_object_name")
    ordering_fields = ("created_at", "probability", "miss_distance_km", "time_to_tca_days")
    ordering = ("-created_at",)

    def get_queryset(self):
        return CollisionPrediction.objects.select_related("cdm", "created_by")

    @extend_schema(
        request=PredictionRequestSerializer,
        responses={201: PredictionSerializer},
        description="Assess a stored CDM. Set `save=false` to compute without persisting.",
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="run",
        permission_classes=[IsAuthenticated, IsNotViewerOrReadOnly],
        throttle_scope="prediction",
    )
    def run(self, request):
        serializer = PredictionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        cdm = data["cdm"]
        conjunction = cdm_to_conjunction(cdm, hard_body_radius_m=data.get("hard_body_radius_m"))
        result = run_assessment(conjunction, monte_carlo_samples=data.get("monte_carlo_samples"))

        if not data["save"]:
            return Response({"cdm": cdm.id, **result.as_dict()})

        prediction = persist_prediction(cdm, result, request.user)
        log_activity(
            request,
            ActivityLog.Action.PREDICTION_RUN,
            f"{cdm.message_id}: {result.risk_level} @ {result.probability:.2e}",
            cdm_id=cdm.id,
            prediction_id=prediction.id,
            risk_level=result.risk_level,
        )
        return Response(PredictionSerializer(prediction).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request=AdhocPredictionSerializer,
        responses={200: None},
        description=(
            "Assess a conjunction from raw state vectors without storing a CDM. "
            "Intended for what-if analysis; nothing is persisted."
        ),
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="adhoc",
        permission_classes=[IsAuthenticated, IsNotViewerOrReadOnly],
        throttle_scope="prediction",
    )
    def adhoc(self, request):
        serializer = AdhocPredictionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        conjunction = payload_to_conjunction(serializer.validated_data)
        result = run_assessment(
            conjunction, monte_carlo_samples=serializer.validated_data.get("monte_carlo_samples")
        )

        return Response({**result.as_dict(), "tracks": orbit_tracks(conjunction)})
