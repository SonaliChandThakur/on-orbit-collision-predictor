"""Registration, login, token handling, and password changes."""


from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User


class AuthTests(APITestCase):
    def test_register_returns_tokens_and_creates_profile(self):
        response = self.client.post(
            reverse("register"),
            {
                "email": "New.User@example.com",
                "password": "OrbitalMechanics9",
                "password_confirm": "OrbitalMechanics9",
                "first_name": "New",
                "organization": "CSA",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

        user = User.objects.get(email="new.user@example.com")
        self.assertEqual(user.role, User.Role.ANALYST)
        self.assertTrue(hasattr(user, "profile"))

    def test_registration_cannot_self_assign_admin(self):
        # `role` is not a writable field on the register serializer, so a
        # privilege-escalation attempt must be silently ignored, not honoured.
        response = self.client.post(
            reverse("register"),
            {
                "email": "sneaky@example.com",
                "password": "OrbitalMechanics9",
                "password_confirm": "OrbitalMechanics9",
                "role": "ADMIN",
                "is_staff": True,
                "is_superuser": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email="sneaky@example.com")
        self.assertEqual(user.role, User.Role.ANALYST)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_mismatched_passwords_rejected(self):
        response = self.client.post(
            reverse("register"),
            {
                "email": "mismatch@example.com",
                "password": "OrbitalMechanics9",
                "password_confirm": "SomethingElse9",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_duplicate_email_rejected(self):
        User.objects.create_user(email="taken@example.com", password="OrbitalMechanics9")

        response = self.client.post(
            reverse("register"),
            {
                "email": "TAKEN@example.com",
                "password": "OrbitalMechanics9",
                "password_confirm": "OrbitalMechanics9",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_returns_user_payload(self):
        User.objects.create_user(email="pilot@example.com", password="OrbitalMechanics9")

        response = self.client.post(
            reverse("login"),
            {"email": "pilot@example.com", "password": "OrbitalMechanics9"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["email"], "pilot@example.com")

    def test_endpoints_require_authentication(self):
        self.assertEqual(
            self.client.get(reverse("cdm-list")).status_code, status.HTTP_401_UNAUTHORIZED
        )

    def test_change_password_requires_the_current_one(self):
        user = User.objects.create_user(email="pw@example.com", password="OrbitalMechanics9")
        self.client.force_authenticate(user)

        wrong = self.client.post(
            reverse("change-password"),
            {"current_password": "nope", "new_password": "BrandNewPass12"},
            format="json",
        )
        self.assertEqual(wrong.status_code, status.HTTP_400_BAD_REQUEST)

        right = self.client.post(
            reverse("change-password"),
            {"current_password": "OrbitalMechanics9", "new_password": "BrandNewPass12"},
            format="json",
        )
        self.assertEqual(right.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertTrue(user.check_password("BrandNewPass12"))
