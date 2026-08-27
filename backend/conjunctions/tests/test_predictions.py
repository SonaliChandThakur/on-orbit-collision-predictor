"""Assessment endpoints: stored CDMs, ad-hoc state vectors, and visualisation."""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from conjunctions.models import CollisionPrediction
from conjunctions.tests.factories import ccsds_payload


class PredictionTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="analyst@example.com", password="OrbitalMechanics9"
        )
        self.client.force_authenticate(self.user)
        create = self.client.post(reverse("cdm-create"), ccsds_payload(), format="json")
        self.cdm_id = create.data["id"]

    def test_run_prediction_persists_a_result(self):
        response = self.client.post(
            reverse("prediction-run"),
            {"cdm": self.cdm_id, "monte_carlo_samples": 20_000},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        prediction = CollisionPrediction.objects.get(pk=response.data["id"])

        self.assertGreater(prediction.probability, 0.0)
        self.assertLessEqual(prediction.probability, 1.0)
        self.assertIn(prediction.risk_level, dict(CollisionPrediction.RiskLevel.choices))
        self.assertTrue(prediction.rationale)

    def test_analytic_and_monte_carlo_agree(self):
        response = self.client.post(
            reverse("prediction-run"),
            {"cdm": self.cdm_id, "monte_carlo_samples": 200_000},
            format="json",
        )
        data = response.data

        analytic = data["analytic_probability"]
        sampled = data["monte_carlo_probability"]
        error = data["monte_carlo_standard_error"]

        self.assertLess(abs(analytic - sampled), 5.0 * error + 1e-9)

    def test_save_false_computes_without_persisting(self):
        response = self.client.post(
            reverse("prediction-run"),
            {"cdm": self.cdm_id, "save": False, "monte_carlo_samples": 20_000},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(CollisionPrediction.objects.count(), 0)

    def test_adhoc_prediction_needs_no_cdm(self):
        response = self.client.post(
            reverse("prediction-adhoc"),
            {
                "tca": (timezone.now() + timedelta(days=1)).isoformat(),
                "monte_carlo_samples": 20_000,
                "primary": {
                    "object_name": "RCM-1",
                    "object_type": "PAYLOAD",
                    "maneuverable": True,
                    "position_km": [7000.0, 0.0, 0.0],
                    "velocity_km_s": [0.0, 7.546, 0.0],
                    "cr_r": 2500.0,
                    "ct_t": 40000.0,
                    "cn_n": 3600.0,
                },
                "secondary": {
                    "object_name": "DEBRIS",
                    "object_type": "DEBRIS",
                    "position_km": [7000.0, 0.0, 0.2],
                    "velocity_km_s": [0.0, 0.0, 7.546],
                    "cr_r": 10000.0,
                    "ct_t": 250000.0,
                    "cn_n": 14400.0,
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertGreater(response.data["probability"], 0.0)
        self.assertEqual(CollisionPrediction.objects.count(), 0)
        self.assertEqual(len(response.data["tracks"]["primary"]), 180)

    def test_adhoc_rejects_zero_velocity(self):
        response = self.client.post(
            reverse("prediction-adhoc"),
            {
                "tca": (timezone.now() + timedelta(days=1)).isoformat(),
                "primary": {
                    "position_km": [7000.0, 0.0, 0.0],
                    "velocity_km_s": [0.0, 0.0, 0.0],
                },
                "secondary": {
                    "position_km": [7000.0, 0.0, 0.2],
                    "velocity_km_s": [0.0, 0.0, 7.546],
                },
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_visualisation_returns_both_orbit_tracks(self):
        response = self.client.get(reverse("cdm-visualisation", args=[self.cdm_id]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["primary"]), 180)
        self.assertEqual(len(response.data["secondary"]), 180)
