"""The single, versioned contract between the backend and the risk engine (``assessment-input-1.0``).

The backend builds one dict of this shape and passes it to :func:`risk_engine.assess`.  Both
information sources travel together; either may be empty.  Missing metrics stay ``None``/absent and are
never turned into zero.  Plain Python (no pydantic) so the engine keeps its small dependency list.

    {"schema_version": "assessment-input-1.0", "project_id": "1", "assessment_id": "7",
     "project_context": {"methodology": "Agile", "phase": "Development"},
     "project_metrics": {"overdue_tasks": {"value": 6, "source": "jira.csv", "measured_at": "..."}},
     "document_indicators": [{"indicator_id": "IND-1", "type": "unapproved_requirements",
         "assertion": "observed", "description": "...", "evidence_excerpt": "...", "document_id": "3",
         "page": 3, "source_location": "Page 3", "extraction_confidence": 0.9,
         "evidence_status": "VALIDATED", "requires_review": false}]}
"""
from __future__ import annotations

import math
from typing import Any, Dict, List

SCHEMA_VERSION = "assessment-input-1.0"

# Canonical project metrics: name -> (label, kind).  kind: count | percent | number
METRIC_FIELDS: Dict[str, tuple] = {
    "planned_tasks": ("Total planned tasks", "count"),
    "completed_tasks": ("Completed tasks", "count"),
    "in_progress_tasks": ("In-progress tasks", "count"),
    "overdue_tasks": ("Overdue tasks", "count"),
    "blocked_tasks": ("Blocked tasks", "count"),
    "open_defects": ("Open defects", "count"),
    "critical_defects": ("Open critical defects", "count"),
    "resolved_defects": ("Resolved defects", "count"),
    "pending_requirements": ("Requirements awaiting approval", "count"),
    "requirement_changes": ("Requirement changes", "count"),
    "unresolved_dependencies": ("Unresolved dependencies", "count"),
    "planned_progress_pct": ("Planned progress (%)", "percent"),
    "actual_progress_pct": ("Actual progress (%)", "percent"),
    "planned_testing_pct": ("Planned testing progress (%)", "percent"),
    "actual_testing_pct": ("Actual testing progress (%)", "percent"),
    "estimated_effort": ("Estimated effort (person-hours)", "number"),
    "actual_effort": ("Actual effort (person-hours)", "number"),
    "team_capacity_hours": ("Team capacity (hours)", "number"),
    "assigned_hours": ("Assigned work (hours)", "number"),
    "team_size": ("Team size", "count"),
    "ksloc": ("Estimated size (KSLOC)", "number"),
    "product_complexity": ("Product complexity (1-5)", "count"),
    "capability_index": ("Team capability (1-3)", "count"),
    "schedule_pressure_index": ("Schedule pressure index", "number"),
    "defect_trend": ("Defect trend (1-3)", "count"),
}
ASSERTIONS = ("observed", "uncertain", "hypothetical", "negated")
# numeric facts a document indicator may carry (existing engine indicator types)
NUMERIC_DOCUMENT_TYPES = ("requirements_change_count", "defect_density", "defect_resolution_rate", "ksloc", "team_size")


class AssessmentInputError(ValueError):
    """The assessment input does not follow the contract."""


def check_metric(name: str, value: Any) -> float:
    """Return ``value`` as a number if it is valid for metric ``name``; raise otherwise."""
    if name not in METRIC_FIELDS:
        raise AssessmentInputError(f"Unknown metric '{name}'.")
    label, kind = METRIC_FIELDS[name]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise AssessmentInputError(f"{label}: must be a non-negative number, got {value!r}.")
    if kind == "count" and value != int(value):
        raise AssessmentInputError(f"{label}: must be a whole number, got {value}.")
    if kind == "percent" and value > 100:
        raise AssessmentInputError(f"{label}: must be between 0 and 100, got {value}.")
    return int(value) if kind == "count" else float(value)


def validate_input(data: Dict[str, Any]) -> List[str]:
    """Return a list of contract violations (empty = valid)."""
    if not isinstance(data, dict):
        return ["Input must be an object."]
    errors: List[str] = []
    if data.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be '{SCHEMA_VERSION}'.")
    for key in ("project_id", "assessment_id"):
        if data.get(key) in (None, ""):
            errors.append(f"{key} is required.")
    metrics = data.get("project_metrics") or {}
    if not isinstance(metrics, dict):
        errors.append("project_metrics must be an object.")
        metrics = {}
    for name, entry in metrics.items():
        value = entry.get("value") if isinstance(entry, dict) else entry
        if value is None:
            continue
        try:
            check_metric(name, value)
        except AssessmentInputError as exc:
            errors.append(str(exc))
    docs = data.get("document_indicators") or []
    if not isinstance(docs, list):
        errors.append("document_indicators must be a list.")
        docs = []
    for i, d in enumerate(docs):
        if not isinstance(d, dict) or not d.get("indicator_id") or not d.get("type"):
            errors.append(f"document_indicators[{i}] needs indicator_id and type.")
        elif d.get("assertion", "observed") not in ASSERTIONS:
            errors.append(f"document_indicators[{i}].assertion must be one of {ASSERTIONS}.")
    return errors
