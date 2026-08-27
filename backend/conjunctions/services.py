"""Application services: the seam between HTTP handlers and the engine.

Views stay thin by delegating here. Everything in this module is ordinary Python
that can be exercised from a shell or a test without an HTTP request.

This module also owns the process-wide :class:`~engine.ml.predictor.RiskModel`.
The engine deliberately does not read application settings, so the wiring - which
directory the artifacts live in - belongs on this side of the boundary.
"""

from __future__ import annotations

import logging
import threading
from datetime import timedelta

from django.conf import settings
from django.db.models import Count
from django.utils import timezone

from accounts.models import User
from engine import (
    AssessmentResult,
    ConjunctionInput,
    ObjectState,
    assess,
    covariance_from_cdm_fields,
    orbit_tracks,
)
from engine.ml.predictor import RiskModel

from .models import CollisionPrediction, ConjunctionDataMessage, Report

logger = logging.getLogger(__name__)

_model: RiskModel | None = None
_model_lock = threading.Lock()


def get_risk_model() -> RiskModel:
    """Process-wide model handle, pointed at the configured artifact directory.

    Loading is lazy inside :class:`RiskModel` itself, so calling this is cheap
    even when no artifacts exist.
    """
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                _model = RiskModel(settings.COLLISION_ENGINE["MODEL_DIR"])
    return _model


def reset_risk_model() -> None:
    """Drop the cached model so freshly trained artifacts are picked up."""
    global _model
    with _model_lock:
        _model = None


def _maneuverable(value) -> bool:
    return str(value or "").strip().upper() in {"YES", "Y", "TRUE", "1"}


def cdm_to_conjunction(
    cdm: ConjunctionDataMessage, *, hard_body_radius_m: float | None = None
) -> ConjunctionInput:
    """Translate a stored CDM into the engine's normalised input."""
    primary = ObjectState(
        position_km=(cdm.sat1_x, cdm.sat1_y, cdm.sat1_z),
        velocity_km_s=(cdm.sat1_x_dot, cdm.sat1_y_dot, cdm.sat1_z_dot),
        covariance_rtn_m2=covariance_from_cdm_fields(
            cdm.sat1_cr_r, cdm.sat1_ct_r, cdm.sat1_ct_t, cdm.sat1_cn_r, cdm.sat1_cn_t, cdm.sat1_cn_n
        ),
        object_type=cdm.sat1_object_type,
        object_name=cdm.sat1_object_name,
        designator=cdm.sat1_object_designator,
        maneuverable=_maneuverable(cdm.sat1_maneuverable),
        radius_m=cdm.sat1_radius,
    )
    secondary = ObjectState(
        position_km=(cdm.sat2_x, cdm.sat2_y, cdm.sat2_z),
        velocity_km_s=(cdm.sat2_x_dot, cdm.sat2_y_dot, cdm.sat2_z_dot),
        covariance_rtn_m2=covariance_from_cdm_fields(
            cdm.sat2_cr_r, cdm.sat2_ct_r, cdm.sat2_ct_t, cdm.sat2_cn_r, cdm.sat2_cn_t, cdm.sat2_cn_n
        ),
        object_type=cdm.sat2_object_type,
        object_name=cdm.sat2_object_name,
        designator=cdm.sat2_object_designator,
        maneuverable=_maneuverable(cdm.sat2_maneuverable),
        radius_m=cdm.sat2_radius,
    )

    return ConjunctionInput(
        primary=primary,
        secondary=secondary,
        tca=cdm.tca,
        # Lead time is measured from when the CDM was issued, which is what the
        # model was trained on - not from "now", which would drift as the row ages.
        reference_epoch=cdm.creation_date,
        hard_body_radius_m=hard_body_radius_m,
    )


def payload_to_conjunction(data: dict) -> ConjunctionInput:
    """Build a ConjunctionInput from a validated ad-hoc request body."""

    def build(spec: dict) -> ObjectState:
        return ObjectState(
            position_km=tuple(spec["position_km"]),
            velocity_km_s=tuple(spec["velocity_km_s"]),
            covariance_rtn_m2=covariance_from_cdm_fields(
                spec.get("cr_r"),
                spec.get("ct_r"),
                spec.get("ct_t"),
                spec.get("cn_r"),
                spec.get("cn_t"),
                spec.get("cn_n"),
            ),
            object_type=spec.get("object_type") or "UNKNOWN",
            object_name=spec.get("object_name") or "",
            maneuverable=bool(spec.get("maneuverable")),
            radius_m=spec.get("radius_m"),
        )

    return ConjunctionInput(
        primary=build(data["primary"]),
        secondary=build(data["secondary"]),
        tca=data["tca"],
        reference_epoch=data.get("reference_epoch"),
        hard_body_radius_m=data.get("hard_body_radius_m"),
    )


def run_assessment(
    conjunction: ConjunctionInput, *, monte_carlo_samples: int | None = None
) -> AssessmentResult:
    """Run the engine with the configured defaults and the shared model."""
    samples = monte_carlo_samples or settings.COLLISION_ENGINE["MONTE_CARLO_SAMPLES"]
    return assess(conjunction, model=get_risk_model(), monte_carlo_samples=samples)


def persist_prediction(
    cdm: ConjunctionDataMessage, result: AssessmentResult, user: User | None
) -> CollisionPrediction:
    """Store an assessment against its CDM."""
    return CollisionPrediction.objects.create(
        cdm=cdm,
        created_by=user if user and user.is_authenticated else None,
        probability=result.probability,
        analytic_probability=result.analytic_probability,
        monte_carlo_probability=result.monte_carlo_probability,
        monte_carlo_standard_error=result.monte_carlo_standard_error,
        maximum_probability=result.maximum_probability,
        ml_probability=result.ml_probability,
        ml_high_risk_probability=result.ml_high_risk_probability,
        risk_level=result.risk_level,
        recommended_action=result.recommended_action,
        rationale=result.rationale,
        miss_distance_km=result.miss_distance_km,
        relative_speed_km_s=result.relative_speed_km_s,
        mahalanobis_distance=result.mahalanobis_distance,
        hard_body_radius_m=result.hard_body_radius_m,
        time_to_tca_days=result.time_to_tca_days,
        orbital_regime=result.orbital_regime,
        relative_inclination_deg=result.relative_inclination_deg,
        encounter_plane=result.encounter_plane,
        primary_elements=result.primary_elements,
        secondary_elements=result.secondary_elements,
        features=result.features,
        method=result.method,
        model_version=result.model_version,
        compute_ms=result.compute_ms,
    )


def visualisation_payload(cdm: ConjunctionDataMessage) -> dict:
    """Orbit geometry for the 3D viewer, keyed to a stored CDM."""
    conjunction = cdm_to_conjunction(cdm)
    payload = orbit_tracks(conjunction)
    payload["primary_name"] = cdm.sat1_object_name or cdm.sat1_object_designator or "OBJECT1"
    payload["secondary_name"] = cdm.sat2_object_name or cdm.sat2_object_designator or "OBJECT2"
    payload["tca"] = cdm.tca
    payload["miss_distance_km"] = cdm.miss_distance_km
    return payload


def to_ccsds_dict(cdm: ConjunctionDataMessage) -> dict:
    """Render a stored CDM back out in uppercase CCSDS key form."""
    skip = {"id", "created_at", "updated_at", "created_by", "source", "extra_fields"}
    payload: dict = {}

    for field in cdm._meta.fields:
        if field.name in skip:
            continue
        value = getattr(cdm, field.name)
        if value is None:
            continue
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        payload[field.name.upper()] = value

    payload.update(cdm.extra_fields or {})
    return payload


def system_metrics() -> dict:
    """Aggregate counts backing the admin monitoring page."""
    now = timezone.now()
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)

    risk_counts = dict(
        CollisionPrediction.objects.values_list("risk_level")
        .annotate(total=Count("id"))
        .values_list("risk_level", "total")
    )

    return {
        "users": {
            "total": User.objects.count(),
            "active": User.objects.filter(is_active=True).count(),
            "admins": User.objects.filter(role=User.Role.ADMIN).count(),
            "new_this_week": User.objects.filter(date_joined__gte=week_ago).count(),
        },
        "cdms": {
            "total": ConjunctionDataMessage.objects.count(),
            "upcoming": ConjunctionDataMessage.objects.filter(tca__gte=now).count(),
            "ingested_24h": ConjunctionDataMessage.objects.filter(created_at__gte=day_ago).count(),
        },
        "predictions": {
            "total": CollisionPrediction.objects.count(),
            "last_24h": CollisionPrediction.objects.filter(created_at__gte=day_ago).count(),
            "by_risk_level": risk_counts,
            "actionable": CollisionPrediction.objects.filter(
                risk_level__in=["CRITICAL", "HIGH"]
            ).count(),
        },
        "reports": {"total": Report.objects.count()},
    }
