"""Tests for the orbital mechanics and collision-probability code.

These check the engine against closed-form results and against an independent
numerical method, which is the only way to have any confidence in a number that
nobody can measure directly.
"""

from unittest import TestCase

import numpy as np

from engine.constants import R_EARTH, risk_level_for
from engine.orbital import (
    keplerian_from_state,
    orbital_regime,
    rtn_basis,
    rtn_to_eci,
    sample_orbit_track,
)
from engine.physics import (
    build_covariance,
    compute_geometry,
    encounter_plane_basis,
    foster_probability,
    maximum_probability,
    maximum_probability_closed_form,
    monte_carlo_probability,
)


def crossing_conjunction(miss_km: float, sigma_m: float = 100.0):
    """A 90-degree crossing conjunction with isotropic, equal covariances.

    The miss vector is placed along the radial direction, which is perpendicular
    to both velocity vectors and therefore to the relative velocity. That is what
    makes this state a genuine time of closest approach: if the miss vector had
    any component along the relative velocity, the objects would still be closing
    and the true miss distance would be smaller than the separation shown here.
    """
    position1 = np.array([7_000.0, 0.0, 0.0])
    velocity1 = np.array([0.0, 7.546, 0.0])
    position2 = position1 + np.array([miss_km, 0.0, 0.0])
    velocity2 = np.array([0.0, 0.0, 7.546])

    # Split evenly between the two objects, so the combined covariance is the
    # isotropic sigma_m the caller asked for.
    covariance = np.diag([sigma_m**2 / 2.0] * 3)
    return {
        "position1_km": position1,
        "velocity1_km_s": velocity1,
        "covariance1_rtn_m2": covariance,
        "position2_km": position2,
        "velocity2_km_s": velocity2,
        "covariance2_rtn_m2": covariance,
    }


class RtnFrameTests(TestCase):
    def test_basis_is_orthonormal(self):
        position = np.array([6_800.0, 1_200.0, -400.0])
        velocity = np.array([-1.1, 7.0, 1.9])

        basis = rtn_basis(position, velocity)

        np.testing.assert_allclose(basis.T @ basis, np.eye(3), atol=1e-12)
        self.assertAlmostEqual(float(np.linalg.det(basis)), 1.0, places=12)

    def test_radial_axis_points_along_position(self):
        position = np.array([6_800.0, 1_200.0, -400.0])
        velocity = np.array([-1.1, 7.0, 1.9])

        radial = rtn_basis(position, velocity)[:, 0]

        np.testing.assert_allclose(radial, position / np.linalg.norm(position), atol=1e-12)

    def test_rotation_preserves_trace_and_determinant(self):
        # A similarity transform by an orthonormal matrix leaves both invariant.
        covariance = build_covariance(2_500.0, -400.0, 40_000.0, 30.0, -120.0, 8_100.0)
        position = np.array([7_100.0, -300.0, 900.0])
        velocity = np.array([0.3, 7.4, 0.8])

        rotated = rtn_to_eci(covariance, position, velocity)

        self.assertAlmostEqual(np.trace(rotated), np.trace(covariance), places=6)
        self.assertAlmostEqual(
            float(np.linalg.det(rotated)), float(np.linalg.det(covariance)), places=2
        )

    def test_zero_angular_momentum_is_rejected(self):
        with self.assertRaises(ValueError):
            rtn_basis(np.array([7_000.0, 0.0, 0.0]), np.array([1.0, 0.0, 0.0]))


class KeplerianTests(TestCase):
    def test_circular_orbit_elements(self):
        radius = R_EARTH + 500.0
        speed = np.sqrt(398_600.4418 / radius)
        elements = keplerian_from_state([radius, 0.0, 0.0], [0.0, speed, 0.0])

        self.assertAlmostEqual(elements.semi_major_axis_km, radius, places=6)
        self.assertLess(elements.eccentricity, 1e-10)
        self.assertAlmostEqual(elements.inclination_deg, 0.0, places=8)
        # A 500 km circular orbit has a ~94.6 minute period.
        self.assertAlmostEqual(elements.period_minutes, 94.6, delta=0.2)

    def test_polar_orbit_inclination(self):
        radius = R_EARTH + 800.0
        speed = np.sqrt(398_600.4418 / radius)
        elements = keplerian_from_state([radius, 0.0, 0.0], [0.0, 0.0, speed])

        self.assertAlmostEqual(elements.inclination_deg, 90.0, places=6)

    def test_regime_classification(self):
        leo_r = R_EARTH + 600.0
        geo_r = R_EARTH + 35_786.0
        leo_v = np.sqrt(398_600.4418 / leo_r)
        geo_v = np.sqrt(398_600.4418 / geo_r)

        self.assertEqual(orbital_regime([leo_r, 0, 0], [0, leo_v, 0]), "LEO")
        self.assertEqual(orbital_regime([geo_r, 0, 0], [0, geo_v, 0]), "GEO")

    def test_orbit_track_stays_on_the_orbit(self):
        radius = R_EARTH + 700.0
        speed = np.sqrt(398_600.4418 / radius)
        track = sample_orbit_track([radius, 0.0, 0.0], [0.0, speed, 0.0], points=32)

        self.assertEqual(len(track), 32)
        radii = [np.linalg.norm(point) for point in track]
        # A circular orbit's sampled radius must not vary.
        self.assertAlmostEqual(max(radii) - min(radii), 0.0, places=2)


class EncounterPlaneTests(TestCase):
    def test_basis_is_perpendicular_to_relative_velocity(self):
        relative_velocity = np.array([1.0, -2.0, 0.5])
        relative_position = np.array([300.0, 40.0, -90.0])

        basis = encounter_plane_basis(relative_velocity, relative_position)

        np.testing.assert_allclose(basis @ relative_velocity, np.zeros(2), atol=1e-9)
        np.testing.assert_allclose(basis @ basis.T, np.eye(2), atol=1e-12)

    def test_miss_vector_projects_onto_second_axis_only(self):
        # The basis is built so the projected mean is (0, d), which keeps the
        # quadrature well conditioned.
        geometry = compute_geometry(**crossing_conjunction(miss_km=0.2))

        self.assertAlmostEqual(float(geometry.projected_miss[0]), 0.0, places=6)
        self.assertAlmostEqual(abs(float(geometry.projected_miss[1])), 200.0, places=6)

    def test_head_on_geometry_does_not_raise(self):
        # Miss vector parallel to the relative velocity is a degenerate case for
        # the cross-product construction and must fall back cleanly.
        basis = encounter_plane_basis(np.array([0.0, 1.0, 0.0]), np.array([0.0, 5.0, 0.0]))
        np.testing.assert_allclose(basis @ np.array([0.0, 1.0, 0.0]), np.zeros(2), atol=1e-9)

    def test_zero_relative_velocity_is_rejected(self):
        with self.assertRaises(ValueError):
            encounter_plane_basis(np.zeros(3), np.array([1.0, 0.0, 0.0]))


class CollisionProbabilityTests(TestCase):
    def test_matches_small_radius_closed_form(self):
        # For R << sigma the integral collapses to the density at the disc centre
        # times the disc area: Pc -> (R^2 / 2 sigma^2) * exp(-d^2 / 2 sigma^2).
        # That approximation truncates at O((R/sigma)^2), so the tolerance is
        # set to the size of the term being neglected rather than to an
        # arbitrary number of decimal places.
        sigma, miss_m, radius = 100.0, 200.0, 5.0
        geometry = compute_geometry(**crossing_conjunction(miss_km=miss_m / 1000.0, sigma_m=sigma))

        expected = (radius**2 / (2 * sigma**2)) * np.exp(-(miss_m**2) / (2 * sigma**2))
        actual = foster_probability(geometry, radius)

        self.assertAlmostEqual(actual / expected, 1.0, delta=(radius / sigma) ** 2)

    def test_agrees_with_monte_carlo(self):
        geometry = compute_geometry(**crossing_conjunction(miss_km=0.15, sigma_m=120.0))
        radius = 25.0

        analytic = foster_probability(geometry, radius)
        sampled, standard_error = monte_carlo_probability(geometry, radius, samples=400_000)

        # Agreement inside four Monte Carlo standard errors.
        self.assertLess(abs(analytic - sampled), 4.0 * standard_error)

    def test_probability_falls_as_miss_distance_grows(self):
        radius = 20.0
        probabilities = [
            foster_probability(compute_geometry(**crossing_conjunction(miss_km=miss)), radius)
            for miss in (0.05, 0.2, 0.5, 2.0)
        ]

        self.assertEqual(probabilities, sorted(probabilities, reverse=True))

    def test_zero_hard_body_radius_gives_zero(self):
        geometry = compute_geometry(**crossing_conjunction(miss_km=0.1))
        self.assertEqual(foster_probability(geometry, 0.0), 0.0)

    def test_large_radius_saturates_towards_one(self):
        # A hard-body radius far larger than both the miss and the uncertainty
        # means collision is essentially certain.
        geometry = compute_geometry(**crossing_conjunction(miss_km=0.05, sigma_m=30.0))
        self.assertGreater(foster_probability(geometry, 5_000.0), 0.999)

    def test_quadrature_is_converged(self):
        geometry = compute_geometry(**crossing_conjunction(miss_km=0.25, sigma_m=90.0))

        coarse = foster_probability(geometry, 15.0, quadrature_nodes=48)
        fine = foster_probability(geometry, 15.0, quadrature_nodes=192)

        self.assertLess(abs(coarse - fine) / fine, 1e-3)

    def test_maximum_probability_matches_closed_form(self):
        geometry = compute_geometry(**crossing_conjunction(miss_km=0.2, sigma_m=100.0))
        radius = 20.0

        numeric = maximum_probability(geometry, radius)
        closed = maximum_probability_closed_form(geometry, radius)

        self.assertAlmostEqual(numeric / closed, 1.0, places=3)

    def test_maximum_probability_bounds_the_actual_probability(self):
        geometry = compute_geometry(**crossing_conjunction(miss_km=0.4, sigma_m=100.0))
        radius = 12.0

        self.assertGreaterEqual(
            maximum_probability(geometry, radius), foster_probability(geometry, radius)
        )

    def test_indefinite_covariance_is_repaired(self):
        # A covariance rounded to the precision published in a CDM can come back
        # slightly indefinite; the engine must repair rather than crash.
        broken = build_covariance(1.0, 10.0, 1.0, 0.0, 0.0, 1.0)  # not PSD
        geometry = compute_geometry(
            position1_km=np.array([7_000.0, 0.0, 0.0]),
            velocity1_km_s=np.array([0.0, 7.546, 0.0]),
            covariance1_rtn_m2=broken,
            position2_km=np.array([7_000.0, 0.0, 0.1]),
            velocity2_km_s=np.array([0.0, 0.0, 7.546]),
            covariance2_rtn_m2=broken,
        )

        eigenvalues = np.linalg.eigvalsh(geometry.projected_covariance)
        self.assertTrue(np.all(eigenvalues > 0))
        self.assertGreaterEqual(foster_probability(geometry, 10.0), 0.0)


class RiskLadderTests(TestCase):
    def test_thresholds(self):
        self.assertEqual(risk_level_for(2e-3), "CRITICAL")
        self.assertEqual(risk_level_for(5e-4), "HIGH")
        self.assertEqual(risk_level_for(5e-5), "MEDIUM")
        self.assertEqual(risk_level_for(1e-6), "LOW")
        self.assertEqual(risk_level_for(1e-9), "NONE")
        self.assertEqual(risk_level_for(None), "UNKNOWN")

    def test_boundaries_are_inclusive(self):
        self.assertEqual(risk_level_for(1e-4), "HIGH")
        self.assertEqual(risk_level_for(1e-3), "CRITICAL")
