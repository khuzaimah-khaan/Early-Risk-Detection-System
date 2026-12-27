"""Early Risk Detection System - Python risk-intelligence engine (Ahsan's workstream).

Public API:  ``assess_project`` (full pipeline) plus the individual modules
``indicator_matcher``, ``sei_mapper``, ``scoring_engine``, ``mitigation_retriever``,
``historical_similarity`` and ``evaluation_metrics``.
"""
__version__ = "0.1.0"

from .engine import apply_reviewer_scores, assess_project  # noqa: E402  (after __version__, which engine imports)
from .schemas import METRIC_FIELDS, SCHEMA_VERSION, AssessmentInputError  # noqa: E402
from .unified import assess  # noqa: E402

__all__ = ["assess", "assess_project", "apply_reviewer_scores", "AssessmentInputError", "METRIC_FIELDS",
           "SCHEMA_VERSION", "__version__"]
