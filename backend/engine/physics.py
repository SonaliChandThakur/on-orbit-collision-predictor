"""Analytic and Monte Carlo collision-probability computation.

The math implemented here is the standard short-encounter conjunction assessment
formulation used operationally by space agencies:

1.  Both objects' RTN position covariances are rotated into the inertial frame
    and summed. Because the two state estimates are independent, the combined
    uncertainty of the *relative* position is simply ``C1 + C2``.
2.  The encounter is assumed to be short and the relative motion rectilinear, so
    the 3D problem collapses onto the **encounter plane** (also called the
    B-plane) - the plane through the primary object perpendicular to the
    relative velocity vector.
3.  Collision probability is the integral of the projected 2D Gaussian over a
    disc whose radius is the combined hard-body radius (Foster's method,
    NASA JSC-25898).

All internal computation is done in **metres**; the public functions accept
kilometres to match CDM conventions and convert on the way in.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .orbital import rtn_to_eci

KM_TO_M = 1_000.0

# Eigenvalue floor (m^2) applied to the projected covariance. A covariance with
# a near-zero eigenvalue is physically meaningless - it claims sub-millimetre
# knowledge of the orbit - and makes the integral numerically unstable.
_MIN_VARIANCE_M2 = 1e-6


@dataclass
class EncounterGeometry:
    """Relative geometry of a conjunction, resolved on the encounter plane."""

    miss_distance_m: float
    relative_speed_m_s: float
    relative_position_m: np.ndarray
    relative_velocity_m_s: np.ndarray
    #: 2x2 combined position covariance projected onto the encounter plane (m^2).
    projected_covariance: np.ndarray
    #: Miss vector expressed in the encounter-plane basis (m).
    projected_miss: np.ndarray
    #: 1-sigma extents along the principal axes of the projected covariance (m).
    sigma_major_m: float
    sigma_minor_m: float
    #: Correlation coefficient of the projected covariance.
    correlation: float
    #: Miss distance in units of combined sigma - the key dimensionless driver.
    mahalanobis_distance: float
    basis: np.ndarray = field(repr=False, default=None)

    def as_dict(self) -> dict:
        return {
            "miss_distance_m": self.miss_distance_m,
            "relative_speed_m_s": self.relative_speed_m_s,
            "projected_miss_m": [float(v) for v in self.projected_miss],
            "projected_covariance_m2": [[float(v) for v in row] for row in self.projected_covariance],
            "sigma_major_m": self.sigma_major_m,
            "sigma_minor_m": self.sigma_minor_m,
            "correlation": self.correlation,
            "mahalanobis_distance": self.mahalanobis_distance,
        }


def build_covariance(cr_r, ct_r, ct_t, cn_r, cn_t, cn_n) -> np.ndarray:
    """Assemble a symmetric 3x3 RTN position covariance from CDM elements.

    CDMs publish the lower-triangular elements of the covariance in the RTN
    frame, in m^2. The naming follows CCSDS 508.0-B-1: ``CT_R`` is the
    transverse/radial cross-covariance, and so on.
    """
    return np.array(
        [
            [cr_r, ct_r, cn_r],
            [ct_r, ct_t, cn_t],
            [cn_r, cn_t, cn_n],
        ],
        dtype=float,
    )


def _nearest_psd(matrix: np.ndarray, floor: float = _MIN_VARIANCE_M2) -> np.ndarray:
    """Project a symmetric matrix onto the PSD cone with a variance floor.

    Covariances that arrive from an external catalogue are occasionally slightly
    indefinite after rounding to the precision published in the CDM. Clipping the
    eigenvalues is the standard repair and leaves well-formed inputs untouched.
    """
    symmetric = 0.5 * (matrix + matrix.T)
    eigenvalues, eigenvectors = np.linalg.eigh(symmetric)
    clipped = np.clip(eigenvalues, floor, None)
    if np.allclose(clipped, eigenvalues):
        return symmetric
    return eigenvectors @ np.diag(clipped) @ eigenvectors.T


def encounter_plane_basis(relative_velocity: np.ndarray, relative_position: np.ndarray) -> np.ndarray:
    """Return a 2x3 matrix whose rows span the encounter plane.

    The plane is perpendicular to the relative velocity. Row 0 (``xi``) is chosen
    perpendicular to both the relative velocity and the miss vector, so the miss
    vector projects entirely onto row 1 (``zeta``). That choice makes the
    projected mean ``(0, miss)`` which keeps the quadrature well conditioned.
    """
    v_rel = np.asarray(relative_velocity, dtype=float)
    r_rel = np.asarray(relative_position, dtype=float)

    v_norm = np.linalg.norm(v_rel)
    if v_norm < 1e-9:
        raise ValueError("Relative velocity is ~zero; the short-encounter model does not apply.")
    eta = v_rel / v_norm

    xi = np.cross(eta, r_rel)
    xi_norm = np.linalg.norm(xi)
    if xi_norm < 1e-9:
        # Head-on / trailing geometry: the miss vector is parallel to the relative
        # velocity, so any vector perpendicular to eta will do.
        fallback = np.array([1.0, 0.0, 0.0])
        if abs(eta[0]) > 0.9:
            fallback = np.array([0.0, 1.0, 0.0])
        xi = np.cross(eta, fallback)
        xi_norm = np.linalg.norm(xi)
    xi = xi / xi_norm

    zeta = np.cross(xi, eta)
    zeta = zeta / np.linalg.norm(zeta)

    return np.vstack((xi, zeta))


def combined_covariance_eci(
    *,
    position1_km,
    velocity1_km_s,
    covariance1_rtn_m2,
    position2_km,
    velocity2_km_s,
    covariance2_rtn_m2,
) -> np.ndarray:
    """Sum both objects' position covariances in the shared inertial frame (m^2).

    Covariances are published in each object's own RTN frame, so each must be
    rotated before summing. The two state estimates come from independent
    tracking solutions, which is what licenses the plain sum.
    """
    cov1_eci = rtn_to_eci(np.asarray(covariance1_rtn_m2, dtype=float), position1_km, velocity1_km_s)
    cov2_eci = rtn_to_eci(np.asarray(covariance2_rtn_m2, dtype=float), position2_km, velocity2_km_s)
    return _nearest_psd(cov1_eci + cov2_eci)


def compute_geometry(
    *,
    position1_km,
    velocity1_km_s,
    covariance1_rtn_m2,
    position2_km,
    velocity2_km_s,
    covariance2_rtn_m2,
) -> EncounterGeometry:
    """Resolve the conjunction geometry and project the uncertainty to 2D."""
    r1 = np.asarray(position1_km, dtype=float) * KM_TO_M
    v1 = np.asarray(velocity1_km_s, dtype=float) * KM_TO_M
    r2 = np.asarray(position2_km, dtype=float) * KM_TO_M
    v2 = np.asarray(velocity2_km_s, dtype=float) * KM_TO_M

    r_rel = r2 - r1
    v_rel = v2 - v1

    combined = combined_covariance_eci(
        position1_km=position1_km,
        velocity1_km_s=velocity1_km_s,
        covariance1_rtn_m2=covariance1_rtn_m2,
        position2_km=position2_km,
        velocity2_km_s=velocity2_km_s,
        covariance2_rtn_m2=covariance2_rtn_m2,
    )

    basis = encounter_plane_basis(v_rel, r_rel)
    projected_cov = _nearest_psd(basis @ combined @ basis.T)
    projected_miss = basis @ r_rel

    eigenvalues = np.linalg.eigvalsh(projected_cov)
    sigma_minor = float(np.sqrt(max(eigenvalues[0], _MIN_VARIANCE_M2)))
    sigma_major = float(np.sqrt(max(eigenvalues[1], _MIN_VARIANCE_M2)))

    denominator = np.sqrt(projected_cov[0, 0] * projected_cov[1, 1])
    correlation = float(projected_cov[0, 1] / denominator) if denominator > 0 else 0.0

    mahalanobis = float(
        np.sqrt(max(projected_miss @ np.linalg.solve(projected_cov, projected_miss), 0.0))
    )

    return EncounterGeometry(
        miss_distance_m=float(np.linalg.norm(r_rel)),
        relative_speed_m_s=float(np.linalg.norm(v_rel)),
        relative_position_m=r_rel,
        relative_velocity_m_s=v_rel,
        projected_covariance=projected_cov,
        projected_miss=projected_miss,
        sigma_major_m=sigma_major,
        sigma_minor_m=sigma_minor,
        correlation=np.clip(correlation, -1.0, 1.0),
        mahalanobis_distance=mahalanobis,
        basis=basis,
    )


def foster_probability(
    geometry: EncounterGeometry,
    hard_body_radius_m: float,
    *,
    quadrature_nodes: int = 96,
) -> float:
    """Foster's 2D collision probability.

    Integrates the projected Gaussian over the hard-body disc using tensor-product
    Gauss-Legendre quadrature in polar coordinates. The integrand is smooth and
    the domain is a disc, so ~96 nodes per dimension converges to well under 1%
    relative error across the full range of operationally relevant geometries -
    far tighter than the uncertainty in the covariance itself.
    """
    if hard_body_radius_m <= 0:
        return 0.0

    covariance = geometry.projected_covariance
    # Work in the covariance's principal-axis frame: the integrand separates and
    # the exponent is evaluated without a matrix solve inside the loop.
    eigenvalues, eigenvectors = np.linalg.eigh(covariance)
    eigenvalues = np.clip(eigenvalues, _MIN_VARIANCE_M2, None)
    mean = eigenvectors.T @ geometry.projected_miss

    # Gauss-Legendre in the radial direction (smooth, non-periodic) and a uniform
    # midpoint rule in the angular direction, where the integrand is periodic and
    # the trapezoid/midpoint rule converges spectrally.
    nodes, weights = np.polynomial.legendre.leggauss(quadrature_nodes)
    radii = 0.5 * hard_body_radius_m * (nodes + 1.0)
    radial_weights = 0.5 * hard_body_radius_m * weights

    angles = 2.0 * np.pi * (np.arange(quadrature_nodes) + 0.5) / quadrature_nodes
    angular_weights = np.full(quadrature_nodes, 2.0 * np.pi / quadrature_nodes)

    x = np.outer(radii, np.cos(angles)) - mean[0]
    y = np.outer(radii, np.sin(angles)) - mean[1]

    exponent = -0.5 * (x**2 / eigenvalues[0] + y**2 / eigenvalues[1])
    # The Jacobian for polar coordinates is r; fold it into the radial weights.
    integrand = np.exp(exponent) * radii[:, None]

    integral = radial_weights @ integrand @ angular_weights
    normalisation = 1.0 / (2.0 * np.pi * np.sqrt(eigenvalues[0] * eigenvalues[1]))

    return float(np.clip(integral * normalisation, 0.0, 1.0))


def monte_carlo_probability(
    geometry: EncounterGeometry,
    hard_body_radius_m: float,
    *,
    samples: int = 200_000,
    seed: int | None = 12345,
) -> tuple[float, float]:
    """Monte Carlo estimate of Pc, returned as ``(probability, standard_error)``.

    Under the short-encounter assumptions this samples the same distribution the
    Foster integral evaluates analytically, so it is not a higher-fidelity model -
    it is an *independent numerical check* on the quadrature plus a confidence
    interval to report alongside it. Disagreement between the two is a signal
    that the covariance is pathological and the event needs a human look.
    """
    if hard_body_radius_m <= 0:
        return 0.0, 0.0

    rng = np.random.default_rng(seed)
    covariance = _nearest_psd(geometry.projected_covariance)
    cholesky = np.linalg.cholesky(covariance)

    draws = rng.standard_normal((samples, 2)) @ cholesky.T + geometry.projected_miss
    hits = int(np.count_nonzero(np.einsum("ij,ij->i", draws, draws) <= hard_body_radius_m**2))

    probability = hits / samples
    # Wilson-free normal approximation is adequate here; when `hits` is small we
    # fall back to the rule-of-three style bound so the error is never reported
    # as exactly zero.
    if hits == 0:
        standard_error = 3.0 / samples
    else:
        standard_error = float(np.sqrt(probability * (1.0 - probability) / samples))

    return probability, standard_error


def maximum_probability(geometry: EncounterGeometry, hard_body_radius_m: float) -> float:
    """Pc maximised over uniform scalings of the covariance (Alfano's max-Pc).

    Operators use this as a dilution check: if even the worst-case covariance
    scaling keeps Pc below the action threshold, the event can be dismissed
    without waiting for better tracking data.
    """
    if hard_body_radius_m <= 0:
        return 0.0

    def scaled(factor: float) -> float:
        scaled_geometry = EncounterGeometry(
            miss_distance_m=geometry.miss_distance_m,
            relative_speed_m_s=geometry.relative_speed_m_s,
            relative_position_m=geometry.relative_position_m,
            relative_velocity_m_s=geometry.relative_velocity_m_s,
            projected_covariance=geometry.projected_covariance * factor,
            projected_miss=geometry.projected_miss,
            sigma_major_m=geometry.sigma_major_m * np.sqrt(factor),
            sigma_minor_m=geometry.sigma_minor_m * np.sqrt(factor),
            correlation=geometry.correlation,
            mahalanobis_distance=geometry.mahalanobis_distance / np.sqrt(factor),
            basis=geometry.basis,
        )
        return foster_probability(scaled_geometry, hard_body_radius_m, quadrature_nodes=48)

    # Golden-section search over log-scale factors. Pc as a function of the
    # scaling is unimodal, so this converges quickly and robustly.
    golden = (np.sqrt(5.0) - 1.0) / 2.0
    low, high = -8.0, 8.0
    c = high - golden * (high - low)
    d = low + golden * (high - low)
    fc, fd = scaled(10.0**c), scaled(10.0**d)

    for _ in range(40):
        if fc > fd:
            high, d, fd = d, c, fc
            c = high - golden * (high - low)
            fc = scaled(10.0**c)
        else:
            low, c, fc = c, d, fd
            d = low + golden * (high - low)
            fd = scaled(10.0**d)
        if high - low < 1e-4:
            break

    return float(max(fc, fd))


def maximum_probability_closed_form(geometry: EncounterGeometry, hard_body_radius_m: float) -> float:
    """Closed-form max-Pc, valid in the dilution regime where ``R << sigma``.

    Scaling the covariance by ``k`` turns the small-disc approximation into
    ``Pc(k) = R^2 / (2 * s1 * s2 * k) * exp(-M^2 / (2k))`` where ``M`` is the
    Mahalanobis distance. That is maximised at ``k = M^2 / 2``, giving

        Pc_max = R^2 / (e * s1 * s2 * M^2)

    This is ~4 orders of magnitude cheaper than the golden-section search in
    :func:`maximum_probability`, which is what makes it usable inside the
    training-data simulator. The API path uses the exact search.
    """
    if hard_body_radius_m <= 0:
        return 0.0

    sigma_product = max(geometry.sigma_major_m * geometry.sigma_minor_m, 1e-12)
    mahalanobis_sq = max(geometry.mahalanobis_distance**2, 1e-12)
    estimate = hard_body_radius_m**2 / (np.e * sigma_product * mahalanobis_sq)

    return float(np.clip(estimate, 0.0, 1.0))


def hard_body_radius(radius1_m: float, radius2_m: float) -> float:
    """Combined hard-body radius: the sum of the two objects' bounding radii."""
    return float(max(radius1_m, 0.0) + max(radius2_m, 0.0))
