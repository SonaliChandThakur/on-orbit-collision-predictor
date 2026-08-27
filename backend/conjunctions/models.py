"""Conjunction data messages, collision assessments, and analyst reports.

Field naming for :class:`ConjunctionDataMessage` follows CCSDS 508.0-B-1 (the
Conjunction Data Message standard) in lowercase - ``SAT1_X`` becomes ``sat1_x``.
That keeps the mapping between the wire format and the schema obvious, and the
serializer normalises incoming keys so the uppercase CCSDS payloads that
providers actually send are accepted verbatim.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


class ObjectType(models.TextChoices):
    PAYLOAD = "PAYLOAD", "Payload"
    ROCKET_BODY = "ROCKET BODY", "Rocket body"
    DEBRIS = "DEBRIS", "Debris"
    UNKNOWN = "UNKNOWN", "Unknown"
    OTHER = "OTHER", "Other"


class ConjunctionDataMessage(models.Model):
    """A CCSDS Conjunction Data Message describing one screened close approach."""

    class Source(models.TextChoices):
        API = "API", "API ingest"
        MANUAL = "MANUAL", "Manual entry"
        UPLOAD = "UPLOAD", "Bulk upload"
        SEED = "SEED", "Seed data"

    # ---- CDM header ----
    ccsds_cdm_vers = models.CharField(max_length=8, default="1.0")
    creation_date = models.DateTimeField(default=timezone.now)
    originator = models.CharField(max_length=80, blank=True)
    message_for = models.CharField(max_length=120, blank=True)
    message_id = models.CharField(max_length=120, unique=True)

    # ---- Relative metadata ----
    tca = models.DateTimeField("time of closest approach", db_index=True)
    miss_distance = models.FloatField(help_text="Metres, per CCSDS.")
    relative_speed = models.FloatField(null=True, blank=True, help_text="Metres per second.")
    relative_position_r = models.FloatField(null=True, blank=True)
    relative_position_t = models.FloatField(null=True, blank=True)
    relative_position_n = models.FloatField(null=True, blank=True)
    relative_velocity_r = models.FloatField(null=True, blank=True)
    relative_velocity_t = models.FloatField(null=True, blank=True)
    relative_velocity_n = models.FloatField(null=True, blank=True)
    #: Probability as published by the originator, kept for comparison against
    #: the value this system computes.
    collision_probability = models.FloatField(null=True, blank=True)
    collision_probability_method = models.CharField(max_length=60, blank=True)

    # ---- Object 1 (primary) ----
    sat1_object = models.CharField(max_length=32, default="OBJECT1")
    sat1_object_designator = models.CharField(max_length=32, blank=True)
    sat1_catalog_name = models.CharField(max_length=32, blank=True)
    sat1_object_name = models.CharField(max_length=120, blank=True)
    sat1_international_designator = models.CharField(max_length=32, blank=True)
    sat1_object_type = models.CharField(
        max_length=16, choices=ObjectType.choices, default=ObjectType.PAYLOAD
    )
    sat1_operator_organization = models.CharField(max_length=120, blank=True)
    sat1_covariance_method = models.CharField(max_length=32, blank=True)
    sat1_maneuverable = models.CharField(max_length=8, default="YES")
    sat1_reference_frame = models.CharField(max_length=16, default="EME2000")
    sat1_x = models.FloatField(help_text="Kilometres, inertial frame.")
    sat1_y = models.FloatField()
    sat1_z = models.FloatField()
    sat1_x_dot = models.FloatField(help_text="Kilometres per second.")
    sat1_y_dot = models.FloatField()
    sat1_z_dot = models.FloatField()
    sat1_cr_r = models.FloatField(null=True, blank=True, help_text="RTN covariance, m^2.")
    sat1_ct_r = models.FloatField(null=True, blank=True)
    sat1_ct_t = models.FloatField(null=True, blank=True)
    sat1_cn_r = models.FloatField(null=True, blank=True)
    sat1_cn_t = models.FloatField(null=True, blank=True)
    sat1_cn_n = models.FloatField(null=True, blank=True)
    sat1_radius = models.FloatField(null=True, blank=True, help_text="Hard-body radius, metres.")

    # ---- Object 2 (secondary) ----
    sat2_object = models.CharField(max_length=32, default="OBJECT2")
    sat2_object_designator = models.CharField(max_length=32, blank=True)
    sat2_catalog_name = models.CharField(max_length=32, blank=True)
    sat2_object_name = models.CharField(max_length=120, blank=True)
    sat2_international_designator = models.CharField(max_length=32, blank=True)
    sat2_object_type = models.CharField(
        max_length=16, choices=ObjectType.choices, default=ObjectType.DEBRIS
    )
    sat2_operator_organization = models.CharField(max_length=120, blank=True)
    sat2_covariance_method = models.CharField(max_length=32, blank=True)
    sat2_maneuverable = models.CharField(max_length=8, default="NO")
    sat2_reference_frame = models.CharField(max_length=16, default="EME2000")
    sat2_x = models.FloatField()
    sat2_y = models.FloatField()
    sat2_z = models.FloatField()
    sat2_x_dot = models.FloatField()
    sat2_y_dot = models.FloatField()
    sat2_z_dot = models.FloatField()
    sat2_cr_r = models.FloatField(null=True, blank=True)
    sat2_ct_r = models.FloatField(null=True, blank=True)
    sat2_ct_t = models.FloatField(null=True, blank=True)
    sat2_cn_r = models.FloatField(null=True, blank=True)
    sat2_cn_t = models.FloatField(null=True, blank=True)
    sat2_cn_n = models.FloatField(null=True, blank=True)
    sat2_radius = models.FloatField(null=True, blank=True)

    # ---- Bookkeeping ----
    #: Velocity-covariance terms and any vendor extensions we don't model
    #: explicitly. Nothing in the Pc computation needs them, but discarding data
    #: an operator sent us would be wrong.
    extra_fields = models.JSONField(default=dict, blank=True)
    source = models.CharField(max_length=8, choices=Source.choices, default=Source.API)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cdms",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-tca",)
        verbose_name = "conjunction data message"
        verbose_name_plural = "conjunction data messages"
        indexes = [
            models.Index(fields=["-tca"]),
            models.Index(fields=["sat1_object_designator"]),
            models.Index(fields=["sat2_object_designator"]),
            models.Index(fields=["-created_at"]),
        ]

    def __str__(self) -> str:
        primary = self.sat1_object_name or "OBJECT1"
        secondary = self.sat2_object_name or "OBJECT2"
        return f"{self.message_id}: {primary} vs {secondary}"

    @property
    def miss_distance_km(self) -> float:
        return self.miss_distance / 1_000.0

    @property
    def is_upcoming(self) -> bool:
        return self.tca > timezone.now()

    @property
    def lead_time_days(self) -> float:
        return (self.tca - timezone.now()).total_seconds() / 86_400.0


class CollisionPrediction(models.Model):
    """One assessment of one CDM, with the full audit trail of how it was made."""

    class RiskLevel(models.TextChoices):
        CRITICAL = "CRITICAL", "Critical"
        HIGH = "HIGH", "High"
        MEDIUM = "MEDIUM", "Medium"
        LOW = "LOW", "Low"
        NONE = "NONE", "Negligible"
        UNKNOWN = "UNKNOWN", "Unknown"

    class Method(models.TextChoices):
        ENSEMBLE = "ENSEMBLE", "Analytic + ML ensemble"
        ANALYTIC = "ANALYTIC", "Analytic only"

    class Action(models.TextChoices):
        EXECUTE_MANEUVER = "EXECUTE_MANEUVER", "Execute avoidance maneuver"
        PLAN_MANEUVER = "PLAN_MANEUVER", "Plan avoidance maneuver"
        COORDINATE_WITH_OPERATOR = "COORDINATE_WITH_OPERATOR", "Coordinate with operator"
        REQUEST_TRACKING = "REQUEST_TRACKING", "Request additional tracking"
        MONITOR = "MONITOR", "Monitor"
        NO_ACTION = "NO_ACTION", "No action required"

    cdm = models.ForeignKey(
        ConjunctionDataMessage, on_delete=models.CASCADE, related_name="predictions"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="predictions",
    )

    # ---- Probabilities ----
    probability = models.FloatField(help_text="Reported probability: the ensemble output.")
    analytic_probability = models.FloatField(help_text="Foster 2D integral over the hard-body disc.")
    monte_carlo_probability = models.FloatField(null=True, blank=True)
    monte_carlo_standard_error = models.FloatField(null=True, blank=True)
    maximum_probability = models.FloatField(
        null=True, blank=True, help_text="Pc maximised over covariance scalings (dilution check)."
    )
    ml_probability = models.FloatField(null=True, blank=True)
    ml_high_risk_probability = models.FloatField(
        null=True, blank=True, help_text="P(event exceeds the alert threshold at TCA)."
    )

    risk_level = models.CharField(max_length=10, choices=RiskLevel.choices, db_index=True)
    recommended_action = models.CharField(max_length=32, choices=Action.choices)
    rationale = models.JSONField(default=list, blank=True)

    # ---- Geometry ----
    miss_distance_km = models.FloatField()
    relative_speed_km_s = models.FloatField()
    mahalanobis_distance = models.FloatField()
    hard_body_radius_m = models.FloatField()
    time_to_tca_days = models.FloatField()
    orbital_regime = models.CharField(max_length=8, blank=True)
    relative_inclination_deg = models.FloatField(null=True, blank=True)
    encounter_plane = models.JSONField(default=dict, blank=True)
    primary_elements = models.JSONField(default=dict, blank=True)
    secondary_elements = models.JSONField(default=dict, blank=True)

    # ---- Provenance ----
    features = models.JSONField(default=dict, blank=True)
    method = models.CharField(max_length=10, choices=Method.choices, default=Method.ANALYTIC)
    model_version = models.CharField(max_length=32, blank=True)
    compute_ms = models.FloatField(default=0.0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["-created_at"]),
            models.Index(fields=["risk_level", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"Prediction<{self.cdm.message_id}: {self.risk_level} @ {self.probability:.2e}>"

    @property
    def is_actionable(self) -> bool:
        return self.risk_level in (self.RiskLevel.CRITICAL, self.RiskLevel.HIGH)


class Report(models.Model):
    """A saved, shareable collection of predictions with analyst commentary."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        FINAL = "FINAL", "Final"
        ARCHIVED = "ARCHIVED", "Archived"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports"
    )
    title = models.CharField(max_length=200)
    summary = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    predictions = models.ManyToManyField(CollisionPrediction, related_name="reports", blank=True)
    #: Whether other authenticated users may read this report.
    is_shared = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at",)
        indexes = [models.Index(fields=["owner", "-updated_at"])]

    def __str__(self) -> str:
        return self.title

    def highest_risk_level(self) -> str:
        ladder = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "NONE"]
        levels = set(self.predictions.values_list("risk_level", flat=True))
        for level in ladder:
            if level in levels:
                return level
        return "NONE"
