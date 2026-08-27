"""Ingest, browse, and assess Conjunction Data Messages."""

from __future__ import annotations

from django.db.models import OuterRef, Prefetch, Subquery
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.generics import CreateAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import ActivityLog
from accounts.services import log_activity
from common.permissions import IsNotViewerOrReadOnly

from ..filters import CdmFilter
from ..models import CollisionPrediction, ConjunctionDataMessage
from ..serializers import CdmListSerializer, CdmSerializer, PredictionSerializer
from ..services import (
    cdm_to_conjunction,
    persist_prediction,
    run_assessment,
    to_ccsds_dict,
    visualisation_payload,
)


def cdm_queryset():
    """Base queryset with the most recent assessment annotated onto each row.

    Annotating rather than denormalising a column onto the CDM means risk-level
    filtering and sorting work without a cached value that could drift out of
    sync with the assessments themselves.
    """
    latest = Prefetch(
        "predictions", queryset=CollisionPrediction.objects.order_by("-created_at")
    )
    latest_prediction = CollisionPrediction.objects.filter(cdm=OuterRef("pk")).order_by(
        "-created_at"
    )
    return (
        ConjunctionDataMessage.objects.prefetch_related(latest)
        .select_related("created_by")
        .annotate(
            latest_risk=Subquery(latest_prediction.values("risk_level")[:1]),
            latest_pc=Subquery(latest_prediction.values("probability")[:1]),
        )
    )


class CdmViewSet(viewsets.ModelViewSet):
    """Ingest, browse, and assess Conjunction Data Messages."""

    permission_classes = [IsAuthenticated, IsNotViewerOrReadOnly]
    filterset_class = CdmFilter
    # Declared so `@action(throttle_scope=...)` can override it per action; None
    # means ScopedRateThrottle sits out the un-decorated routes.
    throttle_scope = None
    search_fields = (
        "message_id",
        "originator",
        "sat1_object_name",
        "sat2_object_name",
        "sat1_object_designator",
        "sat2_object_designator",
    )
    ordering_fields = ("tca", "miss_distance", "created_at", "collision_probability", "latest_pc")
    ordering = ("-tca",)

    def get_queryset(self):
        return cdm_queryset()

    def get_serializer_class(self):
        return CdmListSerializer if self.action == "list" else CdmSerializer

    def perform_create(self, serializer):
        cdm = serializer.save(
            created_by=self.request.user, source=ConjunctionDataMessage.Source.API
        )
        log_activity(
            self.request,
            ActivityLog.Action.CDM_CREATED,
            f"Ingested {cdm.message_id}",
            message_id=cdm.message_id,
            cdm_id=cdm.id,
        )

    def perform_destroy(self, instance):
        message_id = instance.message_id
        instance.delete()
        log_activity(self.request, ActivityLog.Action.CDM_DELETED, f"Deleted {message_id}")

    @extend_schema(
        request=CdmSerializer(many=True),
        responses={201: CdmListSerializer(many=True)},
        description="Ingest many CDMs in one request. Rejects the whole batch if any entry is invalid.",
    )
    @action(detail=False, methods=["post"], url_path="bulk")
    def bulk_create(self, request):
        if not isinstance(request.data, list):
            return Response(
                {"error": {"message": "Expected a JSON array of CDM objects.", "status": 400}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = CdmSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        created = serializer.save(
            created_by=request.user, source=ConjunctionDataMessage.Source.UPLOAD
        )

        log_activity(
            request,
            ActivityLog.Action.CDM_CREATED,
            f"Bulk ingested {len(created)} CDMs",
            count=len(created),
        )
        return Response(CdmListSerializer(created, many=True).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request=None,
        responses={201: PredictionSerializer},
        description="Run the collision engine against this CDM and store the result.",
    )
    @action(detail=True, methods=["post"], throttle_scope="prediction")
    def predict(self, request, pk=None):
        cdm = self.get_object()
        result = run_assessment(cdm_to_conjunction(cdm))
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

    @extend_schema(responses={200: None}, description="Orbit geometry for the 3D viewer.")
    @action(detail=True, methods=["get"])
    def visualisation(self, request, pk=None):
        return Response(visualisation_payload(self.get_object()))

    @extend_schema(responses={200: None}, description="This CDM re-rendered in CCSDS key form.")
    @action(detail=True, methods=["get"])
    def ccsds(self, request, pk=None):
        return Response(to_ccsds_dict(self.get_object()))


class CdmCreateView(CreateAPIView):
    """``POST /api/cdms/create/`` - the ingest path published to CDM providers.

    Functionally identical to ``POST /api/cdms/``; kept as a named route because
    it is the URL providers are configured against, and changing a published
    integration endpoint is not something to do for tidiness.
    """

    serializer_class = CdmSerializer
    permission_classes = [IsAuthenticated, IsNotViewerOrReadOnly]
    queryset = ConjunctionDataMessage.objects.all()

    def perform_create(self, serializer):
        cdm = serializer.save(
            created_by=self.request.user, source=ConjunctionDataMessage.Source.API
        )
        log_activity(
            self.request,
            ActivityLog.Action.CDM_CREATED,
            f"Ingested {cdm.message_id}",
            message_id=cdm.message_id,
            cdm_id=cdm.id,
        )
