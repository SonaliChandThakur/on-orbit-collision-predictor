"""Train the collision-risk-evolution model.

Run via the management command so Django settings (and therefore the artifact
directory) are configured::

    python manage.py train_model --events 8000

Two heads are trained on the same feature matrix:

``regressor``
    Predicts ``log10(Pc)`` as it will stand in the final CDM before TCA.

``classifier``
    Predicts ``P(Pc_final >= 1e-4)`` - the probability the event will still be
    above the operational alert threshold once tracking has converged. Trained
    with isotonic calibration because the downstream decision is a threshold on
    the score, so calibration matters more than raw ranking.

The report always includes a **persistence baseline**: "assume the final
probability equals the one in the current CDM". Any model that cannot beat that
is not worth deploying, and printing it keeps the comparison honest.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from joblib import dump
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    mean_absolute_error,
    r2_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.model_selection import GroupShuffleSplit

from ..constants import MANEUVER_THRESHOLD
from .artifacts import MODEL_VERSION, artifact_paths
from .features import FEATURE_NAMES, to_matrix
from .simulator import generate_dataset

TARGET_KEY = "__target_log_pc"


def _split_by_event(rows, groups, test_fraction: float, seed: int):
    """Hold out whole conjunction events, never individual CDMs."""
    splitter = GroupShuffleSplit(n_splits=1, test_size=test_fraction, random_state=seed)
    indices = np.arange(len(rows))
    train_index, test_index = next(splitter.split(indices, groups=np.asarray(groups)))
    return train_index, test_index


def train(
    output_dir: Path,
    *,
    n_events: int = 8_000,
    seed: int = 20241118,
    test_fraction: float = 0.2,
    compute_importance: bool = True,
) -> dict:
    """Generate data, fit both heads, persist artifacts, and return the report."""
    started = time.perf_counter()

    rows, groups = generate_dataset(n_events=n_events, seed=seed)
    if not rows:
        raise RuntimeError("Simulator produced no training rows.")

    targets = np.array([row.pop(TARGET_KEY) for row in rows], dtype=float)
    design = to_matrix(rows)

    train_index, test_index = _split_by_event(rows, groups, test_fraction, seed)
    x_train, x_test = design[train_index], design[test_index]
    y_train, y_test = targets[train_index], targets[test_index]

    alert_threshold = float(np.log10(MANEUVER_THRESHOLD))
    labels_train = (y_train >= alert_threshold).astype(int)
    labels_test = (y_test >= alert_threshold).astype(int)

    regressor = HistGradientBoostingRegressor(
        loss="absolute_error",  # log-Pc has heavy tails; L1 keeps them from dominating
        max_iter=500,
        learning_rate=0.06,
        max_leaf_nodes=31,
        min_samples_leaf=40,
        l2_regularization=1.0,
        early_stopping=True,
        validation_fraction=0.15,
        n_iter_no_change=30,
        random_state=seed,
    )
    regressor.fit(x_train, y_train)

    base_classifier = HistGradientBoostingClassifier(
        max_iter=400,
        learning_rate=0.06,
        max_leaf_nodes=31,
        min_samples_leaf=40,
        l2_regularization=1.0,
        early_stopping=True,
        validation_fraction=0.15,
        n_iter_no_change=30,
        random_state=seed,
    )
    classifier = CalibratedClassifierCV(base_classifier, method="isotonic", cv=3)

    single_class = len(np.unique(labels_train)) < 2
    if not single_class:
        classifier.fit(x_train, labels_train)

    # ---- Evaluation -------------------------------------------------------
    predictions = regressor.predict(x_test)

    # Persistence baseline: carry the current CDM's probability forward unchanged.
    current_log_pc_column = FEATURE_NAMES.index("log10_pc_analytic")
    baseline = x_test[:, current_log_pc_column]

    report: dict = {
        "model_version": MODEL_VERSION,
        "trained_at": None,  # stamped by the caller, which has Django's clock
        "n_events": n_events,
        "n_rows": int(len(rows)),
        "n_train_rows": int(len(train_index)),
        "n_test_rows": int(len(test_index)),
        "seed": seed,
        "feature_names": list(FEATURE_NAMES),
        "alert_threshold_pc": MANEUVER_THRESHOLD,
        "regression": {
            "target": "log10(Pc) in the final CDM before TCA",
            "mae": float(mean_absolute_error(y_test, predictions)),
            "rmse": float(root_mean_squared_error(y_test, predictions)),
            "r2": float(r2_score(y_test, predictions)),
            "baseline_mae": float(mean_absolute_error(y_test, baseline)),
            "baseline_rmse": float(root_mean_squared_error(y_test, baseline)),
            "baseline_r2": float(r2_score(y_test, baseline)),
        },
        "classification": None,
        "training_seconds": None,
        "feature_importance": None,
    }

    improvement = report["regression"]["baseline_mae"] - report["regression"]["mae"]
    report["regression"]["mae_improvement_over_baseline"] = float(improvement)

    if not single_class and len(np.unique(labels_test)) > 1:
        scores = classifier.predict_proba(x_test)[:, 1]
        report["classification"] = {
            "target": f"Pc in the final CDM >= {MANEUVER_THRESHOLD:g}",
            "positive_rate": float(labels_test.mean()),
            "roc_auc": float(roc_auc_score(labels_test, scores)),
            "average_precision": float(average_precision_score(labels_test, scores)),
            "brier_score": float(brier_score_loss(labels_test, scores)),
        }

    if compute_importance:
        # Permutation importance on a capped sample keeps this to a few seconds
        # while still ranking the drivers reliably.
        sample = min(len(x_test), 3_000)
        result = permutation_importance(
            regressor,
            x_test[:sample],
            y_test[:sample],
            n_repeats=5,
            random_state=seed,
            scoring="neg_mean_absolute_error",
        )
        ranked = sorted(
            # strict: one importance per feature. A mismatch would silently
            # mislabel the rankings, which is worse than failing loudly.
            zip(FEATURE_NAMES, result.importances_mean, strict=True),
            key=lambda pair: pair[1],
            reverse=True,
        )
        report["feature_importance"] = [
            {"feature": name, "importance": float(value)} for name, value in ranked[:12]
        ]

    report["training_seconds"] = float(time.perf_counter() - started)

    # ---- Persist ----------------------------------------------------------
    paths = artifact_paths(output_dir)
    paths.directory.mkdir(parents=True, exist_ok=True)

    dump(regressor, paths.regressor)
    if not single_class:
        dump(classifier, paths.classifier)

    paths.metadata.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report
