"""Accounts, roles, and the audit trail.

Authentication is by email; ``username`` is retained as a display name only.
"""

from __future__ import annotations

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import MinValueValidator
from django.db import models


class UserManager(BaseUserManager):
    """Manager for the email-as-username custom user model."""

    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address.")
        email = self.normalize_email(email)
        extra_fields.setdefault("username", email.split("@")[0][:150])

        # Usernames stay unique without forcing the caller to invent one.
        base_username = extra_fields["username"]
        suffix = 1
        while self.model.objects.filter(username=extra_fields["username"]).exists():
            extra_fields["username"] = f"{base_username[:145]}{suffix}"
            suffix += 1

        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", User.Role.ADMIN)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Account model. Authentication is by email; ``username`` is display-only."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Administrator"
        ANALYST = "ANALYST", "Conjunction Analyst"
        OPERATOR = "OPERATOR", "Satellite Operator"
        VIEWER = "VIEWER", "Viewer"

    email = models.EmailField("email address", unique=True)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.ANALYST)
    organization = models.CharField(max_length=160, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    class Meta:
        ordering = ("-date_joined",)
        indexes = [models.Index(fields=["role"])]

    def __str__(self) -> str:
        return self.email

    @property
    def is_admin(self) -> bool:
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def can_write(self) -> bool:
        """Viewers get read-only access to everything."""
        return self.role != self.Role.VIEWER


class Profile(models.Model):
    """Extended, editable profile details, created automatically per user."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    display_name = models.CharField(max_length=120, blank=True)
    title = models.CharField(max_length=120, blank=True)
    bio = models.TextField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    avatar_url = models.URLField(blank=True)
    timezone = models.CharField(max_length=64, default="UTC")
    #: Pc at or above which this user wants to be notified.
    alert_threshold = models.FloatField(default=1e-4, validators=[MinValueValidator(0.0)])
    email_alerts = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Profile<{self.user.email}>"


class ActivityLog(models.Model):
    """Append-only audit trail backing the admin monitoring views."""

    class Action(models.TextChoices):
        LOGIN = "LOGIN", "Signed in"
        REGISTER = "REGISTER", "Registered"
        CDM_CREATED = "CDM_CREATED", "CDM ingested"
        CDM_DELETED = "CDM_DELETED", "CDM deleted"
        PREDICTION_RUN = "PREDICTION_RUN", "Prediction computed"
        REPORT_CREATED = "REPORT_CREATED", "Report created"
        REPORT_UPDATED = "REPORT_UPDATED", "Report updated"
        ROLE_CHANGED = "ROLE_CHANGED", "Role changed"
        USER_DEACTIVATED = "USER_DEACTIVATED", "User deactivated"
        MODEL_TRAINED = "MODEL_TRAINED", "Model retrained"

    actor = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="activity"
    )
    action = models.CharField(max_length=24, choices=Action.choices, db_index=True)
    description = models.CharField(max_length=300, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name_plural = "activity log"

    def __str__(self) -> str:
        who = self.actor.email if self.actor else "system"
        return f"{who} {self.action} @ {self.created_at:%Y-%m-%d %H:%M}"
