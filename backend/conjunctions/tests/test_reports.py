"""Report ownership, sharing, and export."""


from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from conjunctions.models import Report
from conjunctions.tests.factories import ccsds_payload


class ReportTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", password="OrbitalMechanics9")
        self.other = User.objects.create_user(email="other@example.com", password="OrbitalMechanics9")

        self.client.force_authenticate(self.owner)
        cdm = self.client.post(reverse("cdm-create"), ccsds_payload(), format="json")
        prediction = self.client.post(
            reverse("prediction-run"),
            {"cdm": cdm.data["id"], "monte_carlo_samples": 20_000},
            format="json",
        )
        self.prediction_id = prediction.data["id"]

    def test_create_report_with_predictions(self):
        response = self.client.post(
            reverse("report-list"),
            {
                "title": "Weekly summary",
                "summary": "One high-interest event.",
                "prediction_ids": [self.prediction_id],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        report = Report.objects.get(pk=response.data["id"])
        self.assertEqual(report.owner, self.owner)
        self.assertEqual(report.predictions.count(), 1)

    def test_private_report_is_invisible_to_others(self):
        created = self.client.post(
            reverse("report-list"), {"title": "Private"}, format="json"
        )

        self.client.force_authenticate(self.other)
        listing = self.client.get(reverse("report-list"))
        detail = self.client.get(reverse("report-detail", args=[created.data["id"]]))

        self.assertEqual(listing.data["count"], 0)
        self.assertEqual(detail.status_code, status.HTTP_404_NOT_FOUND)

    def test_shared_report_is_readable_but_not_writable(self):
        created = self.client.post(
            reverse("report-list"), {"title": "Shared", "is_shared": True}, format="json"
        )

        self.client.force_authenticate(self.other)
        detail = self.client.get(reverse("report-detail", args=[created.data["id"]]))
        edit = self.client.patch(
            reverse("report-detail", args=[created.data["id"]]),
            {"title": "Hijacked"},
            format="json",
        )

        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(edit.status_code, status.HTTP_403_FORBIDDEN)

    def test_export_includes_the_source_cdm(self):
        created = self.client.post(
            reverse("report-list"),
            {"title": "Export me", "prediction_ids": [self.prediction_id]},
            format="json",
        )

        response = self.client.get(reverse("report-export", args=[created.data["id"]]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["predictions"]), 1)
        self.assertIn("SAT1_OBJECT_NAME", response.data["predictions"][0]["cdm"])
