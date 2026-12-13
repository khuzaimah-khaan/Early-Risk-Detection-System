"""Early Risk Detection System - Python risk-intelligence engine (Ahsan's workstream).

Public API:  ``assess_project`` (full pipeline) plus the individual modules
``indicator_matcher``, ``sei_mapper``, ``scoring_engine``, ``mitigation_retriever``,
``historical_similarity`` and ``evaluation_metrics``.
"""
__version__ = "0.1.0"

from .engine import assess_project  # noqa: E402  (after __version__, which engine imports)

__all__ = ["assess_project", "__version__"]
