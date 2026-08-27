"""Feature engineering for the risk-evolution model.

The model's job is *not* to re-derive collision probability - Foster's integral
already does that exactly under the short-encounter assumptions. Its job is to
predict how the risk will **evolve**: given a CDM issued days before the time of
closest approach, what will the probability look like once tracking has tightened
the covariance and the miss vector has settled?

That framing mirrors the ESA Collision Avoidance Challenge and is the part of
conjunction assessment where a learned model genuinely adds value, because the
convergence behaviour depends on sensor tasking, orbital regime and object type
in ways that are empirical rather than analytic.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

#: Floor applied before taking a logarithm of a probability. 1e-12 is several
#: orders of magnitude below any actionable threshold, so clipping there loses
#: nothing operationally while keeping the feature matrix finite.
LOG_PROBABILITY_FLOOR = 1e-12

ORBITAL_REGIMES = ("LEO", "MEO", "GEO", "HEO")
OBJECT_TYPES = ("PAYLOAD", "ROCKET BODY", "DEBRIS", "UNKNOWN")

FEATURE_NAMES: tuple[str, ...] = (
    "log10_time_to_tca_days",
    "log10_miss_distance_m",
    "log10_relative_speed_m_s",
    "mahalanobis_distance",
    "log10_sigma_major_m",
    "log10_sigma_minor_m",
    "log10_sigma_aspect_ratio",
    "log10_hard_body_radius_m",
    "log10_pc_analytic",
    "log10_pc_max",
    "pc_dilution_margin",
    "relative_inclination_deg",
    "log10_sigma_radial_m",
    "log10_sigma_intrack_m",
    "log10_sigma_crosstrack_m",
    "sat1_maneuverable",
    "sat2_maneuverable",
    *(f"regime_{regime}" for regime in ORBITAL_REGIMES),
    *(f"sat2_type_{object_type.replace(' ', '_')}" for object_type in OBJECT_TYPES),
)


@dataclass(frozen=True)
class FeatureContext:
    """Everything the feature builder needs that isn't already in the geometry."""

    time_to_tca_days: float
    hard_body_radius_m: float
    pc_analytic: float
    pc_max: float
    relative_inclination_deg: float
    sigma_radial_m: float
    sigma_intrack_m: float
    sigma_crosstrack_m: float
    regime: str
    sat2_object_type: str
    sat1_maneuverable: bool
    sat2_maneuverable: bool


def safe_log10(value: float, floor: float = 1e-9) -> float:
    """log10 with a floor, so zero-valued inputs don't produce -inf."""
    return float(np.log10(max(float(value), floor)))


def build_features(geometry, context: FeatureContext) -> dict[str, float]:
    """Assemble the named feature dictionary for one CDM."""
    sigma_major = max(geometry.sigma_major_m, 1e-6)
    sigma_minor = max(geometry.sigma_minor_m, 1e-6)

    log_pc = safe_log10(context.pc_analytic, LOG_PROBABILITY_FLOOR)
    log_pc_max = safe_log10(context.pc_max, LOG_PROBABILITY_FLOOR)

    features: dict[str, float] = {
        "log10_time_to_tca_days": safe_log10(context.time_to_tca_days, 1e-3),
        "log10_miss_distance_m": safe_log10(geometry.miss_distance_m, 1e-3),
        "log10_relative_speed_m_s": safe_log10(geometry.relative_speed_m_s, 1e-3),
        "mahalanobis_distance": float(np.clip(geometry.mahalanobis_distance, 0.0, 1e4)),
        "log10_sigma_major_m": safe_log10(sigma_major),
        "log10_sigma_minor_m": safe_log10(sigma_minor),
        "log10_sigma_aspect_ratio": safe_log10(sigma_major / sigma_minor, 1.0),
        "log10_hard_body_radius_m": safe_log10(context.hard_body_radius_m, 1e-3),
        "log10_pc_analytic": log_pc,
        "log10_pc_max": log_pc_max,
        # How much headroom the event has if the covariance turns out to be
        # mis-scaled. A large margin means the current low Pc is not trustworthy.
        "pc_dilution_margin": log_pc_max - log_pc,
        "relative_inclination_deg": float(np.clip(context.relative_inclination_deg, 0.0, 180.0)),
        "log10_sigma_radial_m": safe_log10(context.sigma_radial_m),
        "log10_sigma_intrack_m": safe_log10(context.sigma_intrack_m),
        "log10_sigma_crosstrack_m": safe_log10(context.sigma_crosstrack_m),
        "sat1_maneuverable": 1.0 if context.sat1_maneuverable else 0.0,
        "sat2_maneuverable": 1.0 if context.sat2_maneuverable else 0.0,
    }

    regime = context.regime if context.regime in ORBITAL_REGIMES else "LEO"
    for candidate in ORBITAL_REGIMES:
        features[f"regime_{candidate}"] = 1.0 if candidate == regime else 0.0

    object_type = (context.sat2_object_type or "UNKNOWN").upper()
    if object_type not in OBJECT_TYPES:
        object_type = "UNKNOWN"
    for candidate in OBJECT_TYPES:
        key = f"sat2_type_{candidate.replace(' ', '_')}"
        features[key] = 1.0 if candidate == object_type else 0.0

    return features


def to_vector(features: dict[str, float]) -> np.ndarray:
    """Order a feature dictionary into the model's expected 1D input vector."""
    return np.array([float(features.get(name, 0.0)) for name in FEATURE_NAMES], dtype=float)


def to_matrix(rows: Iterable[dict[str, float]]) -> np.ndarray:
    """Stack many feature dictionaries into a 2D design matrix."""
    return np.vstack([to_vector(row) for row in rows])


def relative_inclination(velocity1_km_s, position1_km, velocity2_km_s, position2_km) -> float:
    """Angle between the two objects' orbit planes, in degrees.

    Computed as the angle between the specific angular momentum vectors. This is
    the single strongest predictor of relative speed at conjunction, and therefore
    of how quickly the encounter passes through the screening volume.
    """
    h1 = np.cross(np.asarray(position1_km, dtype=float), np.asarray(velocity1_km_s, dtype=float))
    h2 = np.cross(np.asarray(position2_km, dtype=float), np.asarray(velocity2_km_s, dtype=float))
    n1, n2 = np.linalg.norm(h1), np.linalg.norm(h2)
    if n1 < 1e-12 or n2 < 1e-12:
        return 0.0
    cosine = float(np.clip(np.dot(h1, h2) / (n1 * n2), -1.0, 1.0))
    return float(np.degrees(np.arccos(cosine)))
