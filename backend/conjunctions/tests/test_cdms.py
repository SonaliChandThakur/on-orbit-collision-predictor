"""CCSDS ingest: key normalisation, validation, bulk upload, and round-tripping."""


from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from conjunctions.models import ConjunctionDataMessage
from conjunctions.tests.factories import ccsds_payload


class CdmIngestTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="analyst@example.com", password="OrbitalMechanics9"
        )
        self.client.force_authenticate(self.user)

    def test_accepts_uppercase_ccsds_payload(self):
        response = self.client.post(reverse("cdm-create"), ccsds_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        cdm = ConjunctionDataMessage.objects.get(message_id="CDM-TEST-0001")
        self.assertEqual(cdm.sat1_object_name, "RADARSAT-2")
        self.assertAlmostEqual(cdm.miss_distance, 412.5)
        self.assertEqual(cdm.created_by, self.user)

    def test_unknown_fields_are_preserved(self):
        self.client.post(reverse("cdm-create"), ccsds_payload(), format="json")

        cdm = ConjunctionDataMessage.objects.get(message_id="CDM-TEST-0001")
        self.assertEqual(cdm.extra_fields["COMMENT_SCREENING_OPTION"], "COVARIANCE")

    def test_message_id_is_generated_when_omitted(self):
        payload = ccsds_payload()
        payload.pop("MESSAGE_ID")

        response = self.client.post(reverse("cdm-create"), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(response.data["message_id"].startswith("CDM-"))

    def test_missing_state_vector_is_rejected(self):
        payload = ccsds_payload()
        payload.pop("SAT2_X")

        response = self.client.post(reverse("cdm-create"), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sat2_x", response.data["error"]["errors"])

    def test_zero_velocity_is_rejected(self):
        payload = ccsds_payload(SAT2_X_DOT="0.0", SAT2_Y_DOT="0.0", SAT2_Z_DOT="0.0")

        response = self.client.post(reverse("cdm-create"), payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_duplicate_message_id_is_rejected(self):
        self.client.post(reverse("cdm-create"), ccsds_payload(), format="json")
        response = self.client.post(reverse("cdm-create"), ccsds_payload(), format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_bulk_ingest(self):
        payloads = [
            ccsds_payload(MESSAGE_ID=f"CDM-BULK-{index}") for index in range(3)
        ]

        response = self.client.post(reverse("cdm-bulk-create"), payloads, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(ConjunctionDataMessage.objects.count(), 3)

    def test_ccsds_round_trip(self):
        create = self.client.post(reverse("cdm-create"), ccsds_payload(), format="json")
        detail = self.client.get(reverse("cdm-ccsds", args=[create.data["id"]]))

        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["SAT1_OBJECT_NAME"], "RADARSAT-2")
        self.assertEqual(detail.data["COMMENT_SCREENING_OPTION"], "COVARIANCE")

    def test_filter_by_designator_matches_either_object(self):
        self.client.post(reverse("cdm-create"), ccsds_payload(), format="json")

        for designator in ("32382", "34567"):
            response = self.client.get(reverse("cdm-list"), {"object_designator": designator})
            self.assertEqual(response.data["count"], 1, designator)
