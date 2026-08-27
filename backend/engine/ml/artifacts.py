"""Names and locations of the serialized model artifacts.

Kept in its own module so :mod:`engine.ml.predictor` does not have to import
:mod:`engine.ml.training`. Inference happens on every prediction request;
pulling in the training module would drag the simulator and its dependencies
into a code path that never uses them.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

#: Bumped when the feature set or model architecture changes in a way that makes
#: previously written artifacts unusable.
MODEL_VERSION = "1.0.0"

REGRESSOR_FILENAME = "risk_regressor.joblib"
CLASSIFIER_FILENAME = "risk_classifier.joblib"
METADATA_FILENAME = "model_metadata.json"

#: Default artifact location, alongside this package. Callers may point
#: elsewhere; the Django layer reads the directory from settings.
DEFAULT_ARTIFACT_DIR = Path(__file__).resolve().parent / "artifacts"


@dataclass(frozen=True)
class ArtifactPaths:
    """Resolved paths to the three files a trained model is made of."""

    directory: Path
    regressor: Path
    classifier: Path
    metadata: Path

    @property
    def exists(self) -> bool:
        """True when at least the regressor is present; it is the required head."""
        return self.regressor.exists()


def artifact_paths(directory: Path | str | None = None) -> ArtifactPaths:
    """Resolve artifact paths for a directory, defaulting to the package's own."""
    base = Path(directory) if directory is not None else DEFAULT_ARTIFACT_DIR
    return ArtifactPaths(
        directory=base,
        regressor=base / REGRESSOR_FILENAME,
        classifier=base / CLASSIFIER_FILENAME,
        metadata=base / METADATA_FILENAME,
    )
