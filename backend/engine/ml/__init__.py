"""Risk-evolution model: features, simulator, training, and inference.

The model does not compute collision probability - :mod:`engine.physics` does
that exactly. It predicts how the probability will *evolve* between the CDM in
hand and the last one before closest approach.
"""

from .artifacts import MODEL_VERSION, artifact_paths
from .features import FEATURE_NAMES, FeatureContext, build_features, relative_inclination
from .predictor import RiskModel

__all__ = [
    "FEATURE_NAMES",
    "MODEL_VERSION",
    "FeatureContext",
    "RiskModel",
    "artifact_paths",
    "build_features",
    "relative_inclination",
]
