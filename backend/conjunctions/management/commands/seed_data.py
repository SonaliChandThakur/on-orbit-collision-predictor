"""Populate the database with a realistic demo dataset.

The CDMs are produced by the same simulator that generates training data, so the
geometry, covariances and probabilities are internally consistent rather than
random numbers that happen to look plausible. Object names are drawn from the
real Canadian Space Agency fleet and from well-known debris clouds.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

import numpy as np
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import ActivityLog, User
from conjunctions.models import (
    CollisionPrediction,
    ConjunctionDataMessage,
    ObjectType,
    Report,
)
from conjunctions.services import cdm_to_conjunction, persist_prediction, run_assessment
from engine.ml.simulator import generate_event

# Canadian Space Agency and Canadian-operated spacecraft act as the primary
# object, which matches the framing of the project.
CSA_FLEET = [
    ("RADARSAT-2", "32382", "2007-061A", "CSA"),
    ("RCM-1", "44322", "2019-033A", "CSA"),
    ("RCM-2", "44323", "2019-033B", "CSA"),
    ("RCM-3", "44324", "2019-033C", "CSA"),
    ("SCISAT-1", "27858", "2003-036A", "CSA"),
    ("NEOSSAT", "39089", "2013-009D", "CSA"),
    ("M3MSAT", "41605", "2016-040D", "CSA"),
    ("CASSIOPE", "39265", "2013-055A", "CSA"),
    ("NIMIQ-6", "38342", "2012-021A", "TELESAT"),
    ("ANIK F2", "28378", "2004-027A", "TELESAT"),
]

SECONDARY_CATALOGUE = {
    ObjectType.DEBRIS: [
        "COSMOS 2251 DEB",
        "FENGYUN 1C DEB",
        "IRIDIUM 33 DEB",
        "CZ-6A DEB",
        "NOAA 16 DEB",
        "COSMOS 1408 DEB",
    ],
    ObjectType.ROCKET_BODY: ["SL-16 R/B", "CZ-4C R/B", "ATLAS 5 CENTAUR R/B", "FALCON 9 R/B"],
    ObjectType.PAYLOAD: ["STARLINK-3042", "ONEWEB-0288", "COSMOS 2555", "SENTINEL-1B"],
    ObjectType.UNKNOWN: ["UNKNOWN OBJECT", "TBA - TO BE ASSIGNED"],
}

DEMO_USERS = [
    {
        "email": "admin@orbitpredictor.ca",
        "password": "AdminPass123!",
        "role": User.Role.ADMIN,
        "first_name": "Ava",
        "last_name": "Tremblay",
        "organization": "Canadian Space Agency",
        "is_staff": True,
        "is_superuser": True,
    },
    {
        "email": "analyst@orbitpredictor.ca",
        "password": "AnalystPass123!",
        "role": User.Role.ANALYST,
        "first_name": "Noor",
        "last_name": "Haddad",
        "organization": "Canadian Space Agency",
    },
    {
        "email": "operator@orbitpredictor.ca",
        "password": "OperatorPass123!",
        "role": User.Role.OPERATOR,
        "first_name": "Sam",
        "last_name": "Okafor",
        "organization": "Telesat",
    },
    {
        "email": "viewer@orbitpredictor.ca",
        "password": "ViewerPass123!",
        "role": User.Role.VIEWER,
        "first_name": "Riley",
        "last_name": "Chen",
        "organization": "Université de Montréal",
    },
]


class Command(BaseCommand):
    help = "Seed demo users, CDMs, predictions, and reports."

    def add_arguments(self, parser):
        parser.add_argument("--cdms", type=int, default=60, help="Number of CDMs to create.")
        parser.add_argument(
            "--seed", type=int, default=7, help="RNG seed, so the demo data is reproducible."
        )
        parser.add_argument(
            "--flush",
            action="store_true",
            help="Delete existing CDMs, predictions, reports, and activity first.",
        )
        parser.add_argument(
            "--skip-predictions",
            action="store_true",
            help="Create CDMs without running the engine over them.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        rng = np.random.default_rng(options["seed"])

        if options["flush"]:
            self.stdout.write("Clearing existing demo data ...")
            Report.objects.all().delete()
            CollisionPrediction.objects.all().delete()
            ConjunctionDataMessage.objects.all().delete()
            ActivityLog.objects.all().delete()

        users = self._create_users()
        analyst = users["analyst@orbitpredictor.ca"]

        self.stdout.write(f"Generating {options['cdms']} conjunction data messages ...")
        cdms = [self._create_cdm(rng, analyst) for _ in range(options["cdms"])]
        self.stdout.write(self.style.SUCCESS(f"  {len(cdms)} CDMs created."))

        predictions: list[CollisionPrediction] = []
        if not options["skip_predictions"]:
            self.stdout.write("Running the collision engine over each CDM ...")
            for index, cdm in enumerate(cdms, start=1):
                result = run_assessment(
                    cdm_to_conjunction(cdm),
                    # A lighter Monte Carlo keeps seeding to a few seconds; the
                    # analytic integral is unaffected.
                    monte_carlo_samples=40_000,
                )
                predictions.append(persist_prediction(cdm, result, analyst))
                if index % 20 == 0:
                    self.stdout.write(f"  {index}/{len(cdms)} assessed")

            by_level: dict[str, int] = {}
            for prediction in predictions:
                by_level[prediction.risk_level] = by_level.get(prediction.risk_level, 0) + 1
            summary = ", ".join(f"{level}: {count}" for level, count in sorted(by_level.items()))
            self.stdout.write(self.style.SUCCESS(f"  {len(predictions)} predictions ({summary})"))

            self._create_reports(analyst, predictions)

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Seed complete. Demo accounts:"))
        for spec in DEMO_USERS:
            self.stdout.write(f"  {spec['role']:<9} {spec['email']}  /  {spec['password']}")

    # -- users -------------------------------------------------------------
    def _create_users(self) -> dict[str, User]:
        created: dict[str, User] = {}
        for spec in DEMO_USERS:
            spec = dict(spec)
            password = spec.pop("password")
            email = spec.pop("email")

            user = User.objects.filter(email__iexact=email).first()
            if user is None:
                if spec.get("is_superuser"):
                    user = User.objects.create_superuser(email=email, password=password, **spec)
                else:
                    user = User.objects.create_user(email=email, password=password, **spec)
                self.stdout.write(f"  created {email} ({user.role})")
            created[email] = user
        return created

    # -- CDMs --------------------------------------------------------------
    def _create_cdm(self, rng: np.random.Generator, owner: User) -> ConjunctionDataMessage:
        event = generate_event(rng)
        # Pick a random snapshot rather than always the middle one. The lead time
        # of the chosen CDM sets how far out its TCA falls, so varying the index
        # is what spreads the demo conjunctions across the look-ahead window
        # instead of bunching them into a day or two.
        snapshot = event.cdms[int(rng.integers(0, max(len(event.cdms) - 1, 1)))]

        name, designator, intl_designator, operator = CSA_FLEET[
            int(rng.integers(0, len(CSA_FLEET)))
        ]
        secondary_pool = SECONDARY_CATALOGUE.get(event.sat2_object_type, ["UNKNOWN OBJECT"])
        secondary_name = secondary_pool[int(rng.integers(0, len(secondary_pool)))]

        # The CDM was issued some time in the recent past and its TCA sits one
        # lead time after that. Keeping the two tied together matters: the
        # covariance in this snapshot was generated for exactly that lead time,
        # and the engine measures lead from `creation_date`.
        now = timezone.now()
        creation_date = now - timedelta(hours=float(rng.uniform(0.0, 20.0)))
        tca = creation_date + timedelta(days=float(snapshot.time_to_tca_days))

        cov1, cov2 = snapshot.covariance1_rtn_m2, snapshot.covariance2_rtn_m2
        relative_position = (snapshot.position2_km - snapshot.position1_km) * 1_000.0
        relative_velocity = (snapshot.velocity2_km_s - snapshot.velocity1_km_s) * 1_000.0

        return ConjunctionDataMessage.objects.create(
            ccsds_cdm_vers="1.0",
            creation_date=creation_date,
            originator="CSSI/18SDS",
            message_for=name,
            message_id=f"CDM-{uuid.uuid4().hex[:14].upper()}",
            tca=tca,
            miss_distance=float(np.linalg.norm(relative_position)),
            relative_speed=float(np.linalg.norm(relative_velocity)),
            collision_probability=float(event.final_probability),
            collision_probability_method="FOSTER-1992",
            # -- primary --
            sat1_object="OBJECT1",
            sat1_object_designator=designator,
            sat1_catalog_name="SATCAT",
            sat1_object_name=name,
            sat1_international_designator=intl_designator,
            sat1_object_type=ObjectType.PAYLOAD,
            sat1_operator_organization=operator,
            sat1_covariance_method="CALCULATED",
            sat1_maneuverable="YES" if event.sat1_maneuverable else "NO",
            sat1_reference_frame="EME2000",
            sat1_x=float(snapshot.position1_km[0]),
            sat1_y=float(snapshot.position1_km[1]),
            sat1_z=float(snapshot.position1_km[2]),
            sat1_x_dot=float(snapshot.velocity1_km_s[0]),
            sat1_y_dot=float(snapshot.velocity1_km_s[1]),
            sat1_z_dot=float(snapshot.velocity1_km_s[2]),
            sat1_cr_r=float(cov1[0, 0]),
            sat1_ct_r=float(cov1[1, 0]),
            sat1_ct_t=float(cov1[1, 1]),
            sat1_cn_r=float(cov1[2, 0]),
            sat1_cn_t=float(cov1[2, 1]),
            sat1_cn_n=float(cov1[2, 2]),
            # -- secondary --
            sat2_object="OBJECT2",
            sat2_object_designator=str(int(rng.integers(10_000, 99_999))),
            sat2_catalog_name="SATCAT",
            sat2_object_name=secondary_name,
            sat2_international_designator=f"{int(rng.integers(1990, 2024))}-{int(rng.integers(1, 120)):03d}B",
            sat2_object_type=event.sat2_object_type,
            sat2_operator_organization="" if event.sat2_object_type != ObjectType.PAYLOAD else "COMMERCIAL",
            sat2_covariance_method="CALCULATED",
            sat2_maneuverable="YES" if event.sat2_maneuverable else "NO",
            sat2_reference_frame="EME2000",
            sat2_x=float(snapshot.position2_km[0]),
            sat2_y=float(snapshot.position2_km[1]),
            sat2_z=float(snapshot.position2_km[2]),
            sat2_x_dot=float(snapshot.velocity2_km_s[0]),
            sat2_y_dot=float(snapshot.velocity2_km_s[1]),
            sat2_z_dot=float(snapshot.velocity2_km_s[2]),
            sat2_cr_r=float(cov2[0, 0]),
            sat2_ct_r=float(cov2[1, 0]),
            sat2_ct_t=float(cov2[1, 1]),
            sat2_cn_r=float(cov2[2, 0]),
            sat2_cn_t=float(cov2[2, 1]),
            sat2_cn_n=float(cov2[2, 2]),
            extra_fields={
                "RELATIVE_POSITION_R": round(float(relative_position[0]), 3),
                "RELATIVE_POSITION_T": round(float(relative_position[1]), 3),
                "RELATIVE_POSITION_N": round(float(relative_position[2]), 3),
                "ORBITAL_REGIME": event.regime,
            },
            source=ConjunctionDataMessage.Source.SEED,
            created_by=owner,
        )

    # -- reports -----------------------------------------------------------
    def _create_reports(self, owner: User, predictions: list[CollisionPrediction]) -> None:
        actionable = [p for p in predictions if p.risk_level in ("CRITICAL", "HIGH")]
        watchlist = [p for p in predictions if p.risk_level == "MEDIUM"][:10]

        weekly = Report.objects.create(
            owner=owner,
            title="Weekly conjunction summary",
            summary=(
                f"{len(predictions)} screened conjunctions assessed this cycle, "
                f"{len(actionable)} of which are at or above the 1e-4 alert threshold."
            ),
            notes=(
                "Events listed here were assessed with the Foster 2D integral and "
                "cross-checked against a Monte Carlo estimate. Where the risk-evolution "
                "model forecasts a threshold crossing, additional tracking has been "
                "requested ahead of the next screening."
            ),
            status=Report.Status.FINAL,
            is_shared=True,
        )
        weekly.predictions.set(actionable[:20] or predictions[:10])

        if watchlist:
            monitoring = Report.objects.create(
                owner=owner,
                title="Medium-risk watchlist",
                summary="Events below the alert threshold that warrant additional tracking.",
                status=Report.Status.DRAFT,
                is_shared=False,
            )
            monitoring.predictions.set(watchlist)

        self.stdout.write(self.style.SUCCESS("  reports created."))
