"""The collision-assessment engine: one call in, one full assessment out.

This module is the seam between the physics/ML layer and Django. Nothing below
it imports models or serializers, and nothing above it does numerical work.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np

from .constants import (
    DEFAULT_OBJECT_RADIUS_M,
    MANEUVER_THRESHOLD,
    risk_level_for,
)
from .ml.features import FeatureContext, build_features, relative_inclination
from .ml.predictor import RiskModel
from .orbital import keplerian_from_state, orbital_regime, sample_orbit_track
from .physics import (
    build_covariance,
    compute_geometry,
    foster_probability,
    hard_body_radius,
    maximum_probability,
    monte_carlo_probability,
)


@dataclass
class ObjectState:
    """One object's contribution to a conjunction."""

    position_km: tuple[float, float, float]
    velocity_km_s: tuple[float, float, float]
    covariance_rtn_m2: np.ndarray
    object_type: str = "UNKNOWN"
    object_name: str = ""
    designator: str = ""
    maneuverable: bool = False
    radius_m: float | None = None

    @property
    def effective_radius_m(self) -> float:
        if self.radius_m and self.radius_m > 0:
            return float(self.radius_m)
        return DEFAULT_OBJECT_RADIUS_M.get((self.object_type or "UNKNOWN").upper(), 2.0)

    @property
    def sigma_rtn_m(self) -> tuple[float, float, float]:
        diagonal = np.clip(np.diag(self.covariance_rtn_m2), 0.0, None)
        return tuple(float(np.sqrt(v)) for v in diagonal)


@dataclass
class ConjunctionInput:
    """Normalised, unit-consistent input to the engine."""

    primary: ObjectState
    secondary: ObjectState
    tca: datetime
    reference_epoch: datetime | None = None
    hard_body_radius_m: float | None = None

    @property
    def time_to_tca_days(self) -> float:
        epoch = self.reference_epoch or datetime.now(timezone.utc)
        if epoch.tzinfo is None:
            epoch = epoch.replace(tzinfo=timezone.utc)
        tca = self.tca if self.tca.tzinfo else self.tca.replace(tzinfo=timezone.utc)
        delta_days = (tca - epoch).total_seconds() / 86_400.0
        # Events already past TCA, or messages issued after it, are clamped to the
        # shortest lead time the model was trained on rather than extrapolated.
        return float(max(delta_days, 0.01))


@dataclass
class AssessmentResult:
    """Everything the API needs to persist and render one prediction."""

    probability: float
    analytic_probability: float
    monte_carlo_probability: float
    monte_carlo_standard_error: float
    maximum_probability: float
    ml_probability: float | None
    ml_high_risk_probability: float | None
    risk_level: str
    miss_distance_km: float
    relative_speed_km_s: float
    mahalanobis_distance: float
    hard_body_radius_m: float
    time_to_tca_days: float
    orbital_regime: str
    relative_inclination_deg: float
    encounter_plane: dict
    primary_elements: dict
    secondary_elements: dict
    features: dict
    model_version: str
    model_available: bool
    method: str
    recommended_action: str
    rationale: list[str] = field(default_factory=list)
    compute_ms: float = 0.0

    def as_dict(self) -> dict:
        return {
            "probability": self.probability,
            "analytic_probability": self.analytic_probability,
            "monte_carlo_probability": self.monte_carlo_probability,
            "monte_carlo_standard_error": self.monte_carlo_standard_error,
            "maximum_probability": self.maximum_probability,
            "ml_probability": self.ml_probability,
            "ml_high_risk_probability": self.ml_high_risk_probability,
            "risk_level": self.risk_level,
            "miss_distance_km": self.miss_distance_km,
            "relative_speed_km_s": self.relative_speed_km_s,
            "mahalanobis_distance": self.mahalanobis_distance,
            "hard_body_radius_m": self.hard_body_radius_m,
            "time_to_tca_days": self.time_to_tca_days,
            "orbital_regime": self.orbital_regime,
            "relative_inclination_deg": self.relative_inclination_deg,
            "encounter_plane": self.encounter_plane,
            "primary_elements": self.primary_elements,
            "secondary_elements": self.secondary_elements,
            "features": self.features,
            "model_version": self.model_version,
            "model_available": self.model_available,
            "method": self.method,
            "recommended_action": self.recommended_action,
            "rationale": self.rationale,
            "compute_ms": self.compute_ms,
        }


def covariance_from_cdm_fields(
    cr_r, ct_r, ct_t, cn_r, cn_t, cn_n, *, fallback_sigma_m: float = 300.0
) -> np.ndarray:
    """Build an RTN covariance, substituting a default when the CDM omits it.

    A CDM without covariance is not unusual - some providers withhold it - and a
    prediction with a documented default assumption is more useful to an operator
    than a hard failure. The fallback is deliberately pessimistic.
    """
    values = [cr_r, ct_r, ct_t, cn_r, cn_t, cn_n]
    if all(value in (None, "") for value in values):
        variance = fallback_sigma_m**2
        return build_covariance(variance, 0.0, variance * 4.0, 0.0, 0.0, variance)

    numeric = [float(value or 0.0) for value in values]
    return build_covariance(*numeric)


def _recommendation(
    probability: float,
    risk_level: str,
    time_to_tca_days: float,
    primary_maneuverable: bool,
    ml_high_risk: float | None,
    dilution_margin: float,
) -> tuple[str, list[str]]:
    """Turn the numbers into the sentence an operator actually acts on."""
    rationale: list[str] = []

    if risk_level in ("CRITICAL", "HIGH"):
        rationale.append(
            f"Collision probability {probability:.2e} is at or above the "
            f"{MANEUVER_THRESHOLD:g} alert threshold."
        )
        if primary_maneuverable:
            if time_to_tca_days <= 1.0:
                action = "EXECUTE_MANEUVER"
                rationale.append(
                    f"Only {time_to_tca_days * 24:.1f} h remain to TCA - the maneuver "
                    "screening and upload window is closing."
                )
            else:
                action = "PLAN_MANEUVER"
                rationale.append(
                    f"{time_to_tca_days:.1f} days of lead time remain, which is enough to "
                    "design and screen an avoidance maneuver."
                )
        else:
            action = "COORDINATE_WITH_OPERATOR"
            rationale.append(
                "The primary object is not maneuverable; mitigation requires coordination "
                "with the secondary object's operator."
            )
    elif risk_level == "MEDIUM":
        action = "REQUEST_TRACKING"
        rationale.append(
            f"Collision probability {probability:.2e} warrants additional tracking to "
            "tighten the covariance before a maneuver decision."
        )
    elif risk_level == "LOW":
        action = "MONITOR"
        rationale.append(f"Collision probability {probability:.2e} is below the alert threshold.")
    else:
        action = "NO_ACTION"
        rationale.append(
            f"Collision probability {probability:.2e} is negligible; the event is logged only."
        )

    if ml_high_risk is not None and ml_high_risk >= 0.5 and risk_level not in ("CRITICAL", "HIGH"):
        rationale.append(
            f"The risk-evolution model gives a {ml_high_risk:.0%} chance this event crosses the "
            "alert threshold once tracking converges - escalate ahead of the current value."
        )
        if action in ("MONITOR", "NO_ACTION"):
            action = "REQUEST_TRACKING"

    if dilution_margin >= 2.0:
        rationale.append(
            f"Covariance dilution margin is {dilution_margin:.1f} orders of magnitude: the "
            "current low probability is driven by large uncertainty, not by a large miss."
        )

    return action, rationale


def assess(
    conjunction: ConjunctionInput,
    *,
    model: RiskModel | None = None,
    monte_carlo_samples: int = 200_000,
) -> AssessmentResult:
    """Run the full assessment: geometry, analytic Pc, Monte Carlo check, ML forecast.

    ``model`` is supplied by the caller rather than looked up from global state.
    That is what keeps this package free of application configuration, and it
    lets a test point at a specific artifact directory. When it is ``None`` the
    assessment is analytic-only and says so in ``method``.
    """
    started = time.perf_counter()

    primary, secondary = conjunction.primary, conjunction.secondary
    radius = conjunction.hard_body_radius_m or hard_body_radius(
        primary.effective_radius_m, secondary.effective_radius_m
    )

    geometry = compute_geometry(
        position1_km=primary.position_km,
        velocity1_km_s=primary.velocity_km_s,
        covariance1_rtn_m2=primary.covariance_rtn_m2,
        position2_km=secondary.position_km,
        velocity2_km_s=secondary.velocity_km_s,
        covariance2_rtn_m2=secondary.covariance_rtn_m2,
    )

    analytic_pc = foster_probability(geometry, radius)
    mc_pc, mc_error = monte_carlo_probability(geometry, radius, samples=monte_carlo_samples)
    max_pc = maximum_probability(geometry, radius)

    regime = orbital_regime(primary.position_km, primary.velocity_km_s)
    rel_inclination = relative_inclination(
        primary.velocity_km_s, primary.position_km, secondary.velocity_km_s, secondary.position_km
    )

    sigma1 = primary.sigma_rtn_m
    sigma2 = secondary.sigma_rtn_m

    context = FeatureContext(
        time_to_tca_days=conjunction.time_to_tca_days,
        hard_body_radius_m=radius,
        pc_analytic=analytic_pc,
        pc_max=max_pc,
        relative_inclination_deg=rel_inclination,
        sigma_radial_m=float(np.hypot(sigma1[0], sigma2[0])),
        sigma_intrack_m=float(np.hypot(sigma1[1], sigma2[1])),
        sigma_crosstrack_m=float(np.hypot(sigma1[2], sigma2[2])),
        regime=regime,
        sat2_object_type=secondary.object_type,
        sat1_maneuverable=primary.maneuverable,
        sat2_maneuverable=secondary.maneuverable,
    )
    features = build_features(geometry, context)

    ml_result = model.predict(features) if model is not None else None

    if ml_result is not None:
        ml_pc = ml_result["probability"]
        ml_high_risk = ml_result["high_risk_probability"]
        # The reported probability is the *forecast* at TCA - that is the number an
        # operator has to plan against - but it is never allowed to sit below the
        # analytic value, which is a measurement of the CDM in hand rather than a
        # prediction about a future one.
        probability = max(analytic_pc, ml_pc)
        method = "ENSEMBLE"
    else:
        ml_pc = None
        ml_high_risk = None
        probability = analytic_pc
        method = "ANALYTIC"

    risk_level = risk_level_for(probability)
    action, rationale = _recommendation(
        probability=probability,
        risk_level=risk_level,
        time_to_tca_days=conjunction.time_to_tca_days,
        primary_maneuverable=primary.maneuverable,
        ml_high_risk=ml_high_risk,
        dilution_margin=features["pc_dilution_margin"],
    )

    if analytic_pc > 0 and mc_pc > 0:
        disagreement = abs(np.log10(analytic_pc) - np.log10(mc_pc))
        if disagreement > 0.3:
            rationale.append(
                "Analytic and Monte Carlo probabilities disagree by more than a factor of two - "
                "the projected covariance may be ill-conditioned. Manual review recommended."
            )
    elif mc_pc == 0.0 and analytic_pc > 0:
        # Not a disagreement: the probability is simply smaller than this many
        # draws can resolve. Saying so is more useful than showing a bare zero.
        rationale.append(
            f"Monte Carlo returned no hits in {monte_carlo_samples:,} draws, which bounds it "
            f"below {mc_error:.1e}. The probability is too small for sampling to resolve, so "
            "the analytic integral is the only usable estimate here."
        )

    return AssessmentResult(
        probability=probability,
        analytic_probability=analytic_pc,
        monte_carlo_probability=mc_pc,
        monte_carlo_standard_error=mc_error,
        maximum_probability=max_pc,
        ml_probability=ml_pc,
        ml_high_risk_probability=ml_high_risk,
        risk_level=risk_level,
        miss_distance_km=geometry.miss_distance_m / 1_000.0,
        relative_speed_km_s=geometry.relative_speed_m_s / 1_000.0,
        mahalanobis_distance=geometry.mahalanobis_distance,
        hard_body_radius_m=radius,
        time_to_tca_days=conjunction.time_to_tca_days,
        orbital_regime=regime,
        relative_inclination_deg=rel_inclination,
        encounter_plane=geometry.as_dict(),
        primary_elements=keplerian_from_state(primary.position_km, primary.velocity_km_s).as_dict(),
        secondary_elements=keplerian_from_state(
            secondary.position_km, secondary.velocity_km_s
        ).as_dict(),
        features=features,
        model_version=model.version if (model is not None and ml_result) else "analytic-only",
        model_available=ml_result is not None,
        method=method,
        recommended_action=action,
        rationale=rationale,
        compute_ms=(time.perf_counter() - started) * 1_000.0,
    )


def orbit_tracks(conjunction: ConjunctionInput, points: int = 180) -> dict:
    """Sampled orbit paths for the frontend's 3D viewer."""
    return {
        "primary": sample_orbit_track(
            conjunction.primary.position_km, conjunction.primary.velocity_km_s, points
        ),
        "secondary": sample_orbit_track(
            conjunction.secondary.position_km, conjunction.secondary.velocity_km_s, points
        ),
        "primary_position_km": list(conjunction.primary.position_km),
        "secondary_position_km": list(conjunction.secondary.position_km),
    }
