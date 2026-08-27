"""Role enforcement: viewers are read-only and admin routes reject non-admins."""


from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from conjunctions.tests.factories import ccsds_payload


class PermissionTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="admin@example.com", password="OrbitalMechanics9", role=User.Role.ADMIN
        )
        self.analyst = User.objects.create_user(
            email="analyst@example.com", password="OrbitalMechanics9", role=User.Role.ANALYST
        )
        self.viewer = User.objects.create_user(
            email="viewer@example.com", password="OrbitalMechanics9", role=User.Role.VIEWER
        )

    def test_viewer_can_read_but_not_write(self):
        self.client.force_authenticate(self.analyst)
        self.client.post(reverse("cdm-create"), ccsds_payload(), format="json")

        self.client.force_authenticate(self.viewer)
        self.assertEqual(self.client.get(reverse("cdm-list")).status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.client.post(reverse("cdm-create"), ccsds_payload(MESSAGE_ID="X"), format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_endpoints_reject_non_admins(self):
        self.client.force_authenticate(self.analyst)

        self.assertEqual(
            self.client.get(reverse("admin-metrics")).status_code, status.HTTP_403_FORBIDDEN
        )
        self.assertEqual(
            self.client.get(reverse("admin-user-list")).status_code, status.HTTP_403_FORBIDDEN
        )

    def test_admin_can_change_a_role(self):
        self.client.force_authenticate(self.admin)

        response = self.client.patch(
            reverse("admin-user-set-role", args=[self.viewer.id]),
            {"role": User.Role.OPERATOR},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.viewer.refresh_from_db()
        self.assertEqual(self.viewer.role, User.Role.OPERATOR)

    def test_admin_cannot_demote_themselves(self):
        self.client.force_authenticate(self.admin)

        response = self.client.patch(
            reverse("admin-user-set-role", args=[self.admin.id]),
            {"role": User.Role.VIEWER},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, User.Role.ADMIN)
