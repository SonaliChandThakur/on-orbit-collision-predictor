"""Synthetic conjunction generator used to train and evaluate the risk model.

Real CDM archives are export-controlled, so the training set is simulated. The
simulation is not arbitrary noise - it reproduces the three effects that actually
drive risk evolution in operational conjunction assessment:

*   **Covariance shrinkage.** Uncertainty is large days out and tightens as the
    sensor network accumulates tracks. In-track uncertainty dominates and grows
    fastest with lead time, because along-track position error is driven by
    drag-model and epoch errors that integrate over the propagation span.
*   **Miss-vector wander.** The estimated relative position is the truth plus an
    error drawn from the covariance itself, so early CDMs report miss distances
    that can be badly wrong in either direction.
*   **Regime-dependent geometry.** LEO conjunctions are high relative speed and
    near-isotropic in orbit-plane orientation; GEO conjunctions are slow and
    nearly co-planar. That changes both the encounter-plane aspect ratio and how
    the probability converges.

Each generated event yields a sequence of CDMs plus the probability computed from
the final, best-refined CDM - the label the model learns to predict.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..constants import DEFAULT_OBJECT_RADIUS_M, MU_EARTH, R_EARTH
from ..physics import (
    KM_TO_M,
    build_covariance,
    combined_covariance_eci,
    compute_geometry,
    foster_probability,
    maximum_probability_closed_form,
)
from .features import FeatureContext, build_features, relative_inclination

#: Lead time of the final CDM in an event, in days (~2.4 hours before TCA).
FINAL_CDM_LEAD_DAYS = 0.1

#: Regime sampling weights, roughly matching the distribution of screened
#: conjunctions in public conjunction summaries.
REGIME_WEIGHTS = {"LEO": 0.72, "MEO": 0.06, "GEO": 0.16, "HEO": 0.06}

#: Altitude band (km) sampled per regime.
REGIME_ALTITUDES = {
    "LEO": (300.0, 1_600.0),
    "MEO": (8_000.0, 25_000.0),
    "GEO": (35_600.0, 35_990.0),
    "HEO": (1_800.0, 32_000.0),
}

#: Baseline 1-sigma RTN uncertainty (metres) of a *well tracked* object at the
#: final CDM, given as (radial, in-track, cross-track).
REGIME_BASE_SIGMA_M = {
    "LEO": (35.0, 260.0, 55.0),
    "MEO": (60.0, 420.0, 90.0),
    "GEO": (110.0, 900.0, 150.0),
    "HEO": (90.0, 700.0, 130.0),
}

#: Multiplier on the baseline uncertainty by object type. Debris is not actively
#: tracked and has poorly known drag properties, so its covariance is far worse.
OBJECT_TYPE_SIGMA_FACTOR = {
    "PAYLOAD": 1.0,
    "ROCKET BODY": 1.8,
    "DEBRIS": 4.5,
    "UNKNOWN": 6.0,
}

SECONDARY_TYPE_WEIGHTS = {
    "DEBRIS": 0.58,
    "ROCKET BODY": 0.14,
    "PAYLOAD": 0.22,
    "UNKNOWN": 0.06,
}


@dataclass
class SimulatedCdm:
    """One CDM snapshot within a simulated event."""

    time_to_tca_days: float
    position1_km: np.ndarray
    velocity1_km_s: np.ndarray
    covariance1_rtn_m2: np.ndarray
    position2_km: np.ndarray
    velocity2_km_s: np.ndarray
    covariance2_rtn_m2: np.ndarray
    sigma1_rtn_m: tuple[float, float, float]
    sigma2_rtn_m: tuple[float, float, float]


@dataclass
class SimulatedEvent:
    """A conjunction event: a CDM sequence plus the outcome the model predicts."""

    regime: str
    hard_body_radius_m: float
    sat1_object_type: str
    sat2_object_type: str
    sat1_maneuverable: bool
    sat2_maneuverable: bool
    true_miss_distance_m: float
    final_probability: float
    cdms: list[SimulatedCdm] = field(default_factory=list)


def _sample_choice(rng: np.random.Generator, weights: dict[str, float]) -> str:
    keys = list(weights)
    probabilities = np.array([weights[k] for k in keys], dtype=float)
    probabilities /= probabilities.sum()
    return str(rng.choice(keys, p=probabilities))


def _random_circular_state(rng: np.random.Generator, altitude_km: float) -> tuple[np.ndarray, np.ndarray]:
    """A random near-circular state vector at the requested altitude."""
    radius = R_EARTH + altitude_km

    # Uniform point on the sphere.
    cos_lat = rng.uniform(-1.0, 1.0)
    sin_lat = np.sqrt(max(1.0 - cos_lat**2, 0.0))
    longitude = rng.uniform(0.0, 2.0 * np.pi)
    position = radius * np.array(
        [sin_lat * np.cos(longitude), sin_lat * np.sin(longitude), cos_lat]
    )

    # Any direction in the local horizontal plane gives a valid circular orbit.
    radial = position / radius
    reference = np.array([0.0, 0.0, 1.0])
    if abs(float(np.dot(radial, reference))) > 0.95:
        reference = np.array([1.0, 0.0, 0.0])
    east = np.cross(reference, radial)
    east /= np.linalg.norm(east)
    north = np.cross(radial, east)

    azimuth = rng.uniform(0.0, 2.0 * np.pi)
    speed = np.sqrt(MU_EARTH / radius)
    velocity = speed * (np.cos(azimuth) * east + np.sin(azimuth) * north)

    return position, velocity


def _secondary_velocity(
    rng: np.random.Generator,
    position2_km: np.ndarray,
    velocity1_km_s: np.ndarray,
    regime: str,
) -> np.ndarray:
    """Velocity for the secondary object, controlling the relative geometry.

    The secondary is placed on its own circular orbit through the conjunction
    point. The free parameter is the orientation of its velocity within the local
    horizontal plane, which sets the relative inclination and therefore the
    relative speed. GEO objects are all near-equatorial and drift slowly relative
    to one another, so their orbit planes are sampled tightly around the primary's.
    """
    radius = float(np.linalg.norm(position2_km))
    radial = position2_km / radius

    # Project the primary's velocity into the secondary's local horizontal plane
    # to define the "co-planar, same direction" reference.
    in_plane = velocity1_km_s - float(np.dot(velocity1_km_s, radial)) * radial
    norm = np.linalg.norm(in_plane)
    if norm < 1e-9:
        in_plane = np.cross(np.array([0.0, 0.0, 1.0]), radial)
        norm = np.linalg.norm(in_plane)
    along = in_plane / norm
    across = np.cross(radial, along)

    if regime == "GEO":
        # Near-co-planar: relative speeds of metres to hundreds of metres/second.
        angle = np.radians(rng.normal(0.0, 4.0))
    elif regime == "MEO":
        angle = np.radians(rng.normal(0.0, 25.0))
    else:
        # Isotropic orbit-plane orientation, with a floor that keeps the
        # short-encounter (rectilinear) assumption valid.
        angle = np.arccos(rng.uniform(-1.0, 1.0))
        angle = float(np.clip(angle, np.radians(0.35), np.pi))
        if rng.random() < 0.5:
            angle = -angle

    speed = np.sqrt(MU_EARTH / radius)
    return speed * (np.cos(angle) * along + np.sin(angle) * across)


def _sigma_at_lead_time(
    base_sigma_m: tuple[float, float, float],
    type_factor: float,
    lead_days: float,
    growth: tuple[float, float, float],
) -> tuple[float, float, float]:
    """Grow the final-CDM uncertainty backwards to an earlier lead time."""
    scale = max(lead_days, FINAL_CDM_LEAD_DAYS)
    return tuple(
        float(base * type_factor * (scale / FINAL_CDM_LEAD_DAYS) ** exponent)
        # strict: both are 3-tuples (radial, in-track, cross-track) by
        # construction, so a length mismatch is a bug, not a case to tolerate.
        for base, exponent in zip(base_sigma_m, growth, strict=True)
    )


def _covariance_from_sigmas(
    rng: np.random.Generator, sigma_rtn_m: tuple[float, float, float]
) -> np.ndarray:
    """Build an RTN covariance with realistic radial/in-track correlation."""
    sr, st, sn = sigma_rtn_m
    # Radial and in-track errors are strongly correlated for near-circular orbits
    # because both are driven by the same semi-major-axis/epoch error.
    rho_rt = float(np.clip(rng.normal(-0.55, 0.18), -0.95, 0.95))
    rho_rn = float(np.clip(rng.normal(0.0, 0.12), -0.9, 0.9))
    rho_tn = float(np.clip(rng.normal(0.0, 0.12), -0.9, 0.9))

    return build_covariance(
        cr_r=sr**2,
        ct_r=rho_rt * sr * st,
        ct_t=st**2,
        cn_r=rho_rn * sr * sn,
        cn_t=rho_tn * st * sn,
        cn_n=sn**2,
    )


def generate_event(rng: np.random.Generator) -> SimulatedEvent:
    """Generate one conjunction event with its full CDM sequence."""
    regime = _sample_choice(rng, REGIME_WEIGHTS)
    altitude = rng.uniform(*REGIME_ALTITUDES[regime])

    sat1_type = "PAYLOAD"  # The primary is always the operator's own satellite.
    sat2_type = _sample_choice(rng, SECONDARY_TYPE_WEIGHTS)
    sat1_maneuverable = bool(rng.random() < 0.85)
    sat2_maneuverable = bool(sat2_type == "PAYLOAD" and rng.random() < 0.6)

    radius1 = DEFAULT_OBJECT_RADIUS_M[sat1_type] * float(rng.uniform(0.4, 2.2))
    radius2 = DEFAULT_OBJECT_RADIUS_M[sat2_type] * float(rng.uniform(0.4, 2.2))
    combined_radius = radius1 + radius2

    position1, velocity1 = _random_circular_state(rng, altitude)

    # True miss distance, log-uniform from 5 m to 25 km. Most screened events sit
    # in the hundreds of metres to few kilometres band; the tail below 100 m is
    # what generates the high-risk labels.
    true_miss_m = float(10.0 ** rng.uniform(np.log10(5.0), np.log10(25_000.0)))
    direction = rng.normal(size=3)
    direction /= np.linalg.norm(direction)
    # Remove the component along the primary's velocity: at TCA the miss vector is
    # perpendicular to the relative velocity, and for similar orbits that is very
    # nearly perpendicular to the primary's velocity too.
    direction -= float(np.dot(direction, velocity1 / np.linalg.norm(velocity1))) * (
        velocity1 / np.linalg.norm(velocity1)
    )
    direction /= np.linalg.norm(direction)

    position2_true = position1 + direction * (true_miss_m / KM_TO_M)
    velocity2 = _secondary_velocity(rng, position2_true, velocity1, regime)

    base_sigma = REGIME_BASE_SIGMA_M[regime]
    factor1 = OBJECT_TYPE_SIGMA_FACTOR[sat1_type] * float(rng.uniform(0.6, 1.8))
    factor2 = OBJECT_TYPE_SIGMA_FACTOR[sat2_type] * float(rng.uniform(0.6, 1.8))
    # Growth exponents: in-track error grows fastest with propagation span.
    growth = (
        float(rng.uniform(0.55, 0.85)),
        float(rng.uniform(0.95, 1.35)),
        float(rng.uniform(0.5, 0.8)),
    )
    # How well the published covariance actually matches the true error. Values
    # below 1 mean the covariance is optimistic - a real and consequential failure
    # mode that the dilution features are meant to expose.
    realism = float(rng.uniform(0.55, 1.35))

    # CDM epochs: 4-9 snapshots, log-spaced between 7 days out and the final CDM.
    count = int(rng.integers(4, 10))
    lead_times = np.unique(
        np.round(
            10.0 ** np.linspace(np.log10(FINAL_CDM_LEAD_DAYS), np.log10(rng.uniform(3.0, 7.5)), count),
            4,
        )
    )[::-1]

    cdms: list[SimulatedCdm] = []
    for lead in lead_times:
        sigma1 = _sigma_at_lead_time(base_sigma, factor1, float(lead), growth)
        sigma2 = _sigma_at_lead_time(base_sigma, factor2, float(lead), growth)
        cov1 = _covariance_from_sigmas(rng, sigma1)
        cov2 = _covariance_from_sigmas(rng, sigma2)

        # The reported secondary position is the truth plus an error drawn from
        # the combined covariance, scaled by how honest that covariance is.
        combined = combined_covariance_eci(
            position1_km=position1,
            velocity1_km_s=velocity1,
            covariance1_rtn_m2=cov1,
            position2_km=position2_true,
            velocity2_km_s=velocity2,
            covariance2_rtn_m2=cov2,
        )
        cholesky = np.linalg.cholesky(combined)
        error_m = cholesky @ rng.standard_normal(3) * realism
        position2_reported = position2_true + error_m / KM_TO_M

        cdms.append(
            SimulatedCdm(
                time_to_tca_days=float(lead),
                position1_km=position1,
                velocity1_km_s=velocity1,
                covariance1_rtn_m2=cov1,
                position2_km=position2_reported,
                velocity2_km_s=velocity2,
                covariance2_rtn_m2=cov2,
                sigma1_rtn_m=sigma1,
                sigma2_rtn_m=sigma2,
            )
        )

    # The label is the probability carried by the final CDM - the number the
    # operator would actually act on.
    final = cdms[-1]
    final_geometry = compute_geometry(
        position1_km=final.position1_km,
        velocity1_km_s=final.velocity1_km_s,
        covariance1_rtn_m2=final.covariance1_rtn_m2,
        position2_km=final.position2_km,
        velocity2_km_s=final.velocity2_km_s,
        covariance2_rtn_m2=final.covariance2_rtn_m2,
    )
    final_probability = foster_probability(final_geometry, combined_radius, quadrature_nodes=64)

    return SimulatedEvent(
        regime=regime,
        hard_body_radius_m=combined_radius,
        sat1_object_type=sat1_type,
        sat2_object_type=sat2_type,
        sat1_maneuverable=sat1_maneuverable,
        sat2_maneuverable=sat2_maneuverable,
        true_miss_distance_m=true_miss_m,
        final_probability=final_probability,
        cdms=cdms,
    )


def event_to_rows(event: SimulatedEvent) -> list[dict[str, float]]:
    """Turn an event into one training row per non-final CDM.

    The final CDM is excluded because it *is* the label - including it would let
    the model score well by echoing an input it will never have at prediction time.
    """
    rows: list[dict[str, float]] = []

    for cdm in event.cdms[:-1]:
        geometry = compute_geometry(
            position1_km=cdm.position1_km,
            velocity1_km_s=cdm.velocity1_km_s,
            covariance1_rtn_m2=cdm.covariance1_rtn_m2,
            position2_km=cdm.position2_km,
            velocity2_km_s=cdm.velocity2_km_s,
            covariance2_rtn_m2=cdm.covariance2_rtn_m2,
        )
        pc = foster_probability(geometry, event.hard_body_radius_m, quadrature_nodes=48)
        pc_max = maximum_probability_closed_form(geometry, event.hard_body_radius_m)

        sigma_radial = float(np.hypot(cdm.sigma1_rtn_m[0], cdm.sigma2_rtn_m[0]))
        sigma_intrack = float(np.hypot(cdm.sigma1_rtn_m[1], cdm.sigma2_rtn_m[1]))
        sigma_crosstrack = float(np.hypot(cdm.sigma1_rtn_m[2], cdm.sigma2_rtn_m[2]))

        context = FeatureContext(
            time_to_tca_days=cdm.time_to_tca_days,
            hard_body_radius_m=event.hard_body_radius_m,
            pc_analytic=pc,
            pc_max=pc_max,
            relative_inclination_deg=relative_inclination(
                cdm.velocity1_km_s, cdm.position1_km, cdm.velocity2_km_s, cdm.position2_km
            ),
            sigma_radial_m=sigma_radial,
            sigma_intrack_m=sigma_intrack,
            sigma_crosstrack_m=sigma_crosstrack,
            regime=event.regime,
            sat2_object_type=event.sat2_object_type,
            sat1_maneuverable=event.sat1_maneuverable,
            sat2_maneuverable=event.sat2_maneuverable,
        )

        row = build_features(geometry, context)
        row["__target_log_pc"] = float(np.log10(max(event.final_probability, 1e-12)))
        rows.append(row)

    return rows


def generate_dataset(
    n_events: int = 8_000, seed: int = 20241118
) -> tuple[list[dict[str, float]], list[int]]:
    """Generate a full training set.

    Returns the feature rows plus a parallel list of event indices, so the
    train/test split can be made **by event** rather than by row. Splitting by row
    would leak: multiple CDMs from the same conjunction share a label, and the
    model would be scored on events it had already partly seen.
    """
    rng = np.random.default_rng(seed)
    rows: list[dict[str, float]] = []
    groups: list[int] = []

    for index in range(n_events):
        event = generate_event(rng)
        event_rows = event_to_rows(event)
        rows.extend(event_rows)
        groups.extend([index] * len(event_rows))

    return rows, groups
