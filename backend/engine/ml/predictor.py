"""Lazy-loading inference wrapper around the trained risk model.

The model must be optional. On a fresh clone nobody has run ``train_model`` yet,
so when artifacts are missing :class:`RiskModel` reports ``available == False``
and the caller falls back to the analytic probability alone - degraded, but never
an error.

This module takes an explicit artifact directory rather than reading application
settings. That is what keeps :mod:`engine` importable without Django, and it lets
tests point at a temporary directory without touching global configuration.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

import numpy as np

from .artifacts import MODEL_VERSION, artifact_paths
from .features import FEATURE_NAMES, to_vector

logger = logging.getLogger(__name__)

#: Bounds of the range the regressor was trained on. Predictions are clipped
#: here rather than extrapolated; callers should treat a value at the lower bound
#: as "below the floor", not as a point estimate.
LOG_PROBABILITY_MIN = -12.0
LOG_PROBABILITY_MAX = 0.0


class RiskModel:
    """Thread-safe, lazily loaded handle on the serialized model artifacts."""

    def __init__(self, artifact_dir: Path | str | None = None):
        self._paths = artifact_paths(artifact_dir)
        self._lock = threading.Lock()
        self._loaded = False
        self._regressor = None
        self._classifier = None
        self._metadata: dict = {}

    # -- loading -----------------------------------------------------------
    def _load(self) -> None:
        if self._loaded:
            return

        with self._lock:
            if self._loaded:  # Another thread won the race.
                return
            try:
                self._load_unlocked()
            finally:
                self._loaded = True

    def _load_unlocked(self) -> None:
        if not self._paths.exists:
            logger.warning(
                "No trained model in %s - predictions will use the analytic probability "
                "only. Run `manage.py train_model` to enable the risk-evolution forecast.",
                self._paths.directory,
            )
            return

        try:
            from joblib import load

            self._regressor = load(self._paths.regressor)
            if self._paths.classifier.exists():
                self._classifier = load(self._paths.classifier)
            if self._paths.metadata.exists():
                self._metadata = json.loads(self._paths.metadata.read_text(encoding="utf-8"))
        except Exception:  # pragma: no cover - corrupt artifact on disk
            logger.exception("Failed to load risk-model artifacts from %s", self._paths.directory)
            self._regressor = self._classifier = None
            return

        # An artifact trained on a different feature set would silently produce
        # nonsense, so refuse it rather than serving wrong numbers.
        trained_features = self._metadata.get("feature_names")
        if trained_features and list(trained_features) != list(FEATURE_NAMES):
            logger.error(
                "Model artifacts in %s were trained on a different feature set; refusing "
                "to use them. Re-run `manage.py train_model`.",
                self._paths.directory,
            )
            self._regressor = self._classifier = None

    # -- public API --------------------------------------------------------
    @property
    def available(self) -> bool:
        self._load()
        return self._regressor is not None

    @property
    def version(self) -> str:
        self._load()
        return str(self._metadata.get("model_version", MODEL_VERSION))

    @property
    def metadata(self) -> dict:
        self._load()
        return dict(self._metadata)

    def predict(self, features: dict[str, float]) -> dict | None:
        """Forecast the probability this event will carry in its final CDM.

        Returns ``None`` when no model is loaded, which the caller treats as
        "analytic only".
        """
        self._load()
        if self._regressor is None:
            return None

        vector = to_vector(features).reshape(1, -1)

        predicted = float(self._regressor.predict(vector)[0])
        predicted = float(np.clip(predicted, LOG_PROBABILITY_MIN, LOG_PROBABILITY_MAX))

        result = {
            "probability": float(10.0**predicted),
            "log10_probability": predicted,
            "high_risk_probability": None,
            "model_version": self.version,
        }

        if self._classifier is not None:
            try:
                result["high_risk_probability"] = float(
                    self._classifier.predict_proba(vector)[0, 1]
                )
            except Exception:  # pragma: no cover - shape mismatch on a stale artifact
                logger.exception("Risk classifier failed; returning regression output only.")

        return result

    def reload(self) -> None:
        """Drop cached artifacts so the next call re-reads them from disk."""
        with self._lock:
            self._loaded = False
            self._regressor = self._classifier = None
            self._metadata = {}
