"""Train the collision-risk-evolution model and write the artifacts to disk."""

from __future__ import annotations

import json

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import ActivityLog
from engine.ml.training import train


class Command(BaseCommand):
    help = "Simulate conjunction events, train the risk model, and persist the artifacts."

    def add_arguments(self, parser):
        parser.add_argument(
            "--events",
            type=int,
            default=8_000,
            help="Number of conjunction events to simulate (default: 8000).",
        )
        parser.add_argument("--seed", type=int, default=20241118, help="RNG seed.")
        parser.add_argument(
            "--test-fraction",
            type=float,
            default=0.2,
            help="Fraction of events held out for evaluation (default: 0.2).",
        )
        parser.add_argument(
            "--skip-importance",
            action="store_true",
            help="Skip permutation importance, which is the slowest part of the report.",
        )

    def handle(self, *args, **options):
        output_dir = settings.COLLISION_ENGINE["MODEL_DIR"]

        self.stdout.write(
            f"Simulating {options['events']:,} conjunction events "
            f"(seed {options['seed']}) ..."
        )

        report = train(
            output_dir,
            n_events=options["events"],
            seed=options["seed"],
            test_fraction=options["test_fraction"],
            compute_importance=not options["skip_importance"],
        )

        report["trained_at"] = timezone.now().isoformat()
        (output_dir / "model_metadata.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )

        regression = report["regression"]
        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Regression - log10(Pc) at TCA"))
        self.stdout.write(f"  rows (train / test) : {report['n_train_rows']:,} / {report['n_test_rows']:,}")
        self.stdout.write(f"  MAE                 : {regression['mae']:.4f}")
        self.stdout.write(f"  RMSE                : {regression['rmse']:.4f}")
        self.stdout.write(f"  R^2                 : {regression['r2']:.4f}")
        self.stdout.write(
            f"  persistence baseline: MAE {regression['baseline_mae']:.4f} / "
            f"R^2 {regression['baseline_r2']:.4f}"
        )

        improvement = regression["mae_improvement_over_baseline"]
        style = self.style.SUCCESS if improvement > 0 else self.style.WARNING
        self.stdout.write(
            style(f"  improvement over baseline: {improvement:+.4f} MAE (log10 units)")
        )

        if report.get("classification"):
            classification = report["classification"]
            self.stdout.write("")
            self.stdout.write(self.style.MIGRATE_HEADING("Classification - crosses the alert threshold"))
            self.stdout.write(f"  positive rate    : {classification['positive_rate']:.3f}")
            self.stdout.write(f"  ROC AUC          : {classification['roc_auc']:.4f}")
            self.stdout.write(f"  average precision: {classification['average_precision']:.4f}")
            self.stdout.write(f"  Brier score      : {classification['brier_score']:.4f}")

        if report.get("feature_importance"):
            self.stdout.write("")
            self.stdout.write(self.style.MIGRATE_HEADING("Top features (permutation importance)"))
            for entry in report["feature_importance"][:8]:
                self.stdout.write(f"  {entry['importance']:8.4f}  {entry['feature']}")

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                f"Artifacts written to {output_dir} in {report['training_seconds']:.1f}s."
            )
        )

        try:
            ActivityLog.objects.create(
                action=ActivityLog.Action.MODEL_TRAINED,
                description=f"Model {report['model_version']} trained on {report['n_rows']:,} rows",
                metadata={
                    "mae": regression["mae"],
                    "baseline_mae": regression["baseline_mae"],
                    "n_events": report["n_events"],
                },
            )
        except Exception:
            # Training from a shell without migrations applied should still succeed.
            self.stdout.write(self.style.WARNING("Could not write the activity log entry."))
