"""Health and dashboard endpoints."""


from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from conjunctions.tests.factories import ccsds_payload


class MetaEndpointTests(APITestCase):
    def test_health_is_public(self):
        response = self.client.get(reverse("health"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "ok")
        self.assertEqual(response.data["database"], "ok")

    def test_dashboard_summarises_the_window(self):
        user = User.objects.create_user(email="dash@example.com", password="OrbitalMechanics9")
        self.client.force_authenticate(user)
        self.client.post(reverse("cdm-create"), ccsds_payload(), format="json")

        response = self.client.get(reverse("dashboard"), {"days": 7})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["totals"]["cdms"], 1)
        self.assertEqual(response.data["totals"]["upcoming_conjunctions"], 1)
        self.assertEqual(len(response.data["timeline"]), 7)
