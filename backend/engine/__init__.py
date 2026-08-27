"""Conjunction assessment engine.

Orbital mechanics, collision-probability computation, and the risk-evolution
model. **Nothing in this package imports Django.** That boundary is deliberate
and enforced by a test (``engine/tests/test_boundary.py``): numerical code that
can only run inside a web request is numerical code that does not get validated.

The package can be exercised from a plain Python shell:

    >>> from engine import assess, ConjunctionInput, ObjectState
    >>> result = assess(conjunction)
    >>> result.probability

Layout:

``constants``   Physical constants and the operational risk ladder.
``orbital``     RTN frames, Keplerian elements, orbit sampling.
``physics``     Encounter-plane projection, Foster integral, Monte Carlo.
``assessment``  Orchestration: geometry -> probability -> forecast -> action.
``ml``          Feature engineering, the conjunction simulator, training,
                and inference.
"""

from .assessment import (
    AssessmentResult,
    ConjunctionInput,
    ObjectState,
    assess,
    covariance_from_cdm_fields,
    orbit_tracks,
)
from .constants import MANEUVER_THRESHOLD, RISK_THRESHOLDS, risk_level_for
from .physics import (
    EncounterGeometry,
    build_covariance,
    compute_geometry,
    foster_probability,
    hard_body_radius,
    maximum_probability,
    monte_carlo_probability,
)

__all__ = [
    "AssessmentResult",
    "ConjunctionInput",
    "EncounterGeometry",
    "MANEUVER_THRESHOLD",
    "ObjectState",
    "RISK_THRESHOLDS",
    "assess",
    "build_covariance",
    "compute_geometry",
    "covariance_from_cdm_fields",
    "foster_probability",
    "hard_body_radius",
    "maximum_probability",
    "monte_carlo_probability",
    "orbit_tracks",
    "risk_level_for",
]
