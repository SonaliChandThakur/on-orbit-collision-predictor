"""Two-body orbital mechanics helpers.

Everything here operates on inertial (ECI/EME2000) state vectors expressed in
kilometres and kilometres per second, matching the units used by CCSDS CDMs.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .constants import (
    GEO_ALT_KM,
    GEO_BAND_KM,
    LEO_MAX_ALT_KM,
    MEO_MAX_ALT_KM,
    MU_EARTH,
    R_EARTH,
)


@dataclass(frozen=True)
class KeplerianElements:
    """Classical orbital elements derived from an inertial state vector."""

    semi_major_axis_km: float
    eccentricity: float
    inclination_deg: float
    raan_deg: float
    arg_perigee_deg: float
    true_anomaly_deg: float
    period_minutes: float
    perigee_altitude_km: float
    apogee_altitude_km: float

    def as_dict(self) -> dict:
        return asdict(self)


def rtn_basis(position_km: np.ndarray, velocity_km_s: np.ndarray) -> np.ndarray:
    """Return the 3x3 RTN->ECI rotation matrix for a given state.

    Columns are the radial, transverse (in-track) and normal (cross-track) unit
    vectors. CDM covariances are published in this frame, so this matrix is what
    lets us rotate them into the inertial frame before combining the two
    objects' uncertainty.
    """
    r = np.asarray(position_km, dtype=float)
    v = np.asarray(velocity_km_s, dtype=float)

    r_norm = np.linalg.norm(r)
    h = np.cross(r, v)
    h_norm = np.linalg.norm(h)
    if r_norm == 0.0 or h_norm == 0.0:
        raise ValueError("Degenerate state vector: position or angular momentum is zero.")

    radial = r / r_norm
    normal = h / h_norm
    transverse = np.cross(normal, radial)

    return np.column_stack((radial, transverse, normal))


def rtn_to_eci(covariance_rtn: np.ndarray, position_km, velocity_km_s) -> np.ndarray:
    """Rotate an RTN-frame covariance matrix into the inertial frame."""
    rotation = rtn_basis(position_km, velocity_km_s)
    cov = np.asarray(covariance_rtn, dtype=float)
    return rotation @ cov @ rotation.T


def keplerian_from_state(position_km, velocity_km_s) -> KeplerianElements:
    """Convert an inertial state vector to classical orbital elements."""
    r_vec = np.asarray(position_km, dtype=float)
    v_vec = np.asarray(velocity_km_s, dtype=float)

    r = float(np.linalg.norm(r_vec))
    v = float(np.linalg.norm(v_vec))
    if r == 0.0:
        raise ValueError("Position vector has zero magnitude.")

    h_vec = np.cross(r_vec, v_vec)
    h = float(np.linalg.norm(h_vec))

    # Node vector points at the ascending node.
    n_vec = np.cross(np.array([0.0, 0.0, 1.0]), h_vec)
    n = float(np.linalg.norm(n_vec))

    # Eccentricity vector.
    e_vec = ((v**2 - MU_EARTH / r) * r_vec - float(np.dot(r_vec, v_vec)) * v_vec) / MU_EARTH
    ecc = float(np.linalg.norm(e_vec))

    # Specific orbital energy -> semi-major axis.
    energy = v**2 / 2.0 - MU_EARTH / r
    if abs(energy) < 1e-12:
        semi_major = float("inf")
    else:
        semi_major = -MU_EARTH / (2.0 * energy)

    inclination = float(np.degrees(np.arccos(np.clip(h_vec[2] / h, -1.0, 1.0)))) if h else 0.0

    if n > 1e-10:
        raan = float(np.degrees(np.arccos(np.clip(n_vec[0] / n, -1.0, 1.0))))
        if n_vec[1] < 0:
            raan = 360.0 - raan
    else:  # Equatorial orbit: RAAN is undefined, conventionally set to zero.
        raan = 0.0

    if n > 1e-10 and ecc > 1e-10:
        arg_perigee = float(
            np.degrees(np.arccos(np.clip(np.dot(n_vec, e_vec) / (n * ecc), -1.0, 1.0)))
        )
        if e_vec[2] < 0:
            arg_perigee = 360.0 - arg_perigee
    else:
        arg_perigee = 0.0

    if ecc > 1e-10:
        true_anomaly = float(
            np.degrees(np.arccos(np.clip(np.dot(e_vec, r_vec) / (ecc * r), -1.0, 1.0)))
        )
        if np.dot(r_vec, v_vec) < 0:
            true_anomaly = 360.0 - true_anomaly
    else:  # Circular orbit: measure the argument of latitude instead.
        if n > 1e-10:
            true_anomaly = float(
                np.degrees(np.arccos(np.clip(np.dot(n_vec, r_vec) / (n * r), -1.0, 1.0)))
            )
            if r_vec[2] < 0:
                true_anomaly = 360.0 - true_anomaly
        else:
            true_anomaly = float(np.degrees(np.arctan2(r_vec[1], r_vec[0]))) % 360.0

    if np.isfinite(semi_major) and semi_major > 0:
        period_minutes = 2.0 * np.pi * np.sqrt(semi_major**3 / MU_EARTH) / 60.0
        perigee_alt = semi_major * (1.0 - ecc) - R_EARTH
        apogee_alt = semi_major * (1.0 + ecc) - R_EARTH
    else:  # Hyperbolic / parabolic: not a closed orbit.
        period_minutes = float("nan")
        perigee_alt = r - R_EARTH
        apogee_alt = float("nan")

    return KeplerianElements(
        semi_major_axis_km=semi_major,
        eccentricity=ecc,
        inclination_deg=inclination,
        raan_deg=raan,
        arg_perigee_deg=arg_perigee,
        true_anomaly_deg=true_anomaly,
        period_minutes=period_minutes,
        perigee_altitude_km=perigee_alt,
        apogee_altitude_km=apogee_alt,
    )


def orbital_regime(position_km, velocity_km_s=None) -> str:
    """Classify an orbit as LEO / MEO / GEO / HEO from its state vector."""
    r_vec = np.asarray(position_km, dtype=float)
    altitude = float(np.linalg.norm(r_vec)) - R_EARTH

    if velocity_km_s is not None:
        try:
            elements = keplerian_from_state(position_km, velocity_km_s)
            if elements.eccentricity > 0.25:
                return "HEO"
            altitude = (elements.perigee_altitude_km + elements.apogee_altitude_km) / 2.0
        except ValueError:
            pass

    if altitude <= LEO_MAX_ALT_KM:
        return "LEO"
    if abs(altitude - GEO_ALT_KM) <= GEO_BAND_KM:
        return "GEO"
    if altitude <= MEO_MAX_ALT_KM:
        return "MEO"
    return "HEO"


def sample_orbit_track(position_km, velocity_km_s, points: int = 180) -> list[list[float]]:
    """Sample one full revolution of the osculating orbit for 3D rendering.

    Returns a list of ``[x, y, z]`` inertial positions in kilometres. The path is
    generated directly from the conic section (not numerically propagated), which
    is both exact for two-body motion and cheap enough to compute per request.
    """
    elements = keplerian_from_state(position_km, velocity_km_s)
    a = elements.semi_major_axis_km
    e = elements.eccentricity
    if not np.isfinite(a) or a <= 0:
        return []

    inc = np.radians(elements.inclination_deg)
    raan = np.radians(elements.raan_deg)
    argp = np.radians(elements.arg_perigee_deg)

    # Perifocal -> inertial rotation.
    cos_o, sin_o = np.cos(raan), np.sin(raan)
    cos_w, sin_w = np.cos(argp), np.sin(argp)
    cos_i, sin_i = np.cos(inc), np.sin(inc)
    rotation = np.array(
        [
            [cos_o * cos_w - sin_o * sin_w * cos_i, -cos_o * sin_w - sin_o * cos_w * cos_i, sin_o * sin_i],
            [sin_o * cos_w + cos_o * sin_w * cos_i, -sin_o * sin_w + cos_o * cos_w * cos_i, -cos_o * sin_i],
            [sin_w * sin_i, cos_w * sin_i, cos_i],
        ]
    )

    nu = np.linspace(0.0, 2.0 * np.pi, points, endpoint=False)
    p = a * (1.0 - e**2)
    r = p / (1.0 + e * np.cos(nu))
    perifocal = np.vstack((r * np.cos(nu), r * np.sin(nu), np.zeros_like(nu)))
    inertial = rotation @ perifocal

    return [[round(float(v), 3) for v in col] for col in inertial.T]
