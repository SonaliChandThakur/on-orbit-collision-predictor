"""Physical constants and operational thresholds used across the engine."""

# Earth gravitational parameter, km^3/s^2 (EGM-96)
MU_EARTH = 398_600.4418

# Earth equatorial radius, km (WGS-84)
R_EARTH = 6_378.137

# Orbital-regime boundaries expressed as altitude above R_EARTH, km.
LEO_MAX_ALT_KM = 2_000.0
MEO_MAX_ALT_KM = 35_000.0
GEO_ALT_KM = 35_786.0
GEO_BAND_KM = 500.0

# Collision-probability thresholds. These follow the convention used by the
# CSA / NASA CARA conjunction assessment community:
#   >= 1e-3   red   - maneuver planning is initiated
#   >= 1e-4   high  - event is actively tracked, operators notified
#   >= 1e-5   medium- monitored, additional tracking requested
#   >= 1e-7   low   - logged only
RISK_THRESHOLDS = (
    ("CRITICAL", 1e-3),
    ("HIGH", 1e-4),
    ("MEDIUM", 1e-5),
    ("LOW", 1e-7),
)

# Pc at or above which the engine recommends preparing a collision-avoidance
# maneuver, provided the primary object is maneuverable.
MANEUVER_THRESHOLD = 1e-4

# Typical radii (metres) by CCSDS object type, used when the CDM does not carry
# an explicit hard-body radius.
DEFAULT_OBJECT_RADIUS_M = {
    "PAYLOAD": 5.0,
    "ROCKET BODY": 4.0,
    "DEBRIS": 0.5,
    "UNKNOWN": 2.0,
    "OTHER": 2.0,
}


def risk_level_for(probability: float) -> str:
    """Map a collision probability onto the operational risk ladder."""
    if probability is None:
        return "UNKNOWN"
    for label, threshold in RISK_THRESHOLDS:
        if probability >= threshold:
            return label
    return "NONE"
