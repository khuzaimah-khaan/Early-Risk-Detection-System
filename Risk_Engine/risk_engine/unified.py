"""Unified assessment: structured project metrics AND document indicators, one engine.

``assess(input)`` converts both sources into the engine's indicator contract and then calls the
existing :func:`risk_engine.engine.assess_project`.  No second matcher or scorer exists.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from .engine import assess_project
from .knowledge_base import load_kb
from .schemas import (METRIC_FIELDS, NUMERIC_DOCUMENT_TYPES, SCHEMA_VERSION, AssessmentInputError,
                      check_metric, validate_input)

SOURCES = ("metrics", "documents")
# engine indicator -> metric copied without change
DIRECT = {"requirements_change_count": "requirement_changes", "pending_requirements": "pending_requirements",
          "unresolved_dependencies": "unresolved_dependencies", "critical_defects": "critical_defects",
          "team_size": "team_size", "ksloc": "ksloc", "product_complexity": "product_complexity",
          "capability_index": "capability_index", "schedule_pressure_index": "schedule_pressure_index",
          "defect_trend": "defect_trend"}


def _ratio(a, b):
    return None if b == 0 or a > b else round(a / b, 4)


# engine indicator -> (metrics needed, formula text, function returning None when not calculable)
DERIVED = {
    "overdue_task_ratio": (("overdue_tasks", "planned_tasks"), "overdue_tasks / planned_tasks", _ratio),
    "blocked_task_ratio": (("blocked_tasks", "planned_tasks"), "blocked_tasks / planned_tasks", _ratio),
    "progress_shortfall_pct": (("planned_progress_pct", "actual_progress_pct"), "planned - actual progress",
                               lambda p, a: round(p - a, 2)),
    "testing_shortfall_pct": (("planned_testing_pct", "actual_testing_pct"), "planned - actual testing progress",
                              lambda p, a: round(p - a, 2)),
    "defect_resolution_rate": (("resolved_defects", "open_defects"), "resolved / (resolved + open) x 100",
                               lambda r, o: round(100 * r / (r + o), 2) if r + o else None),
    "defect_density": (("open_defects", "resolved_defects", "ksloc"), "(open + resolved) / KSLOC",
                       lambda o, r, k: round((o + r) / k, 2) if k else None),
    "workload_ratio": (("assigned_hours", "team_capacity_hours"), "assigned hours / capacity hours",
                       lambda a, c: round(a / c, 4) if c else None),
}


def _metric_values(metrics: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    out = {}
    for name, entry in metrics.items():
        entry = entry if isinstance(entry, dict) else {"value": entry}
        if entry.get("value") is None:
            continue                                        # unavailable stays unavailable
        out[name] = {"name": name, "label": METRIC_FIELDS[name][0], "value": check_metric(name, entry["value"]),
                     "source": entry.get("source") or "not stated", "measured_at": entry.get("measured_at")}
    return out


def metric_indicators(metrics: Dict[str, Any]) -> Dict[str, Any]:
    """Turn canonical metrics into engine indicators, keeping the metrics and formula behind each one."""
    values = _metric_values(metrics)
    indicators, provenance, unavailable = [], {}, []

    def add(itype: str, value: float, names: Sequence[str], formula: str) -> None:
        used = [values[n] for n in names]
        iid = f"metric-{itype}"
        detail = "; ".join(f"{m['name']} = {m['value']:g}" for m in used)
        indicators.append({
            "indicator_id": iid, "type": itype, "value": value, "extraction_confidence": 1.0, "status": "extracted",
            "document_id": "project-metrics", "document_name": " + ".join(sorted({m["source"] for m in used})),
            "section": "Structured project metrics",
            "evidence_excerpt": f"{detail}" + (f"  ->  {itype} = {value:g}" if formula else "")})
        provenance[iid] = {"indicator_type": itype, "value": value, "calculation": formula or "recorded value",
                           "metrics": used}

    for itype, name in DIRECT.items():
        if name in values:
            add(itype, values[name]["value"], [name], "")
    for itype, (names, formula, fn) in DERIVED.items():
        present = [n for n in names if n in values]
        if len(present) == len(names):
            result = fn(*(values[n]["value"] for n in names))
            if result is None:
                unavailable.append({"indicator": itype, "reason": f"Inputs are inconsistent or zero: {formula}."})
            else:
                add(itype, result, names, formula)
        elif present:
            unavailable.append({"indicator": itype, "reason": "Missing " + ", ".join(n for n in names if n not in values) + "."})
    return {"indicators": indicators, "provenance": provenance, "unavailable": unavailable}


def document_indicators(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Keep only evidence-validated, non-hypothetical document indicators."""
    kb = load_kb(extended=True)
    indicators, excluded, provenance = [], [], {}
    for d in items:
        iid, assertion = str(d["indicator_id"]), d.get("assertion", "observed")

        def skip(reason: str) -> None:
            excluded.append({"indicator_id": iid, "type": d.get("type"), "reason": reason,
                             "description": d.get("description"), "excerpt": d.get("evidence_excerpt")})

        itype = kb.resolve_indicator_type(d.get("type"))
        if d.get("evidence_status") != "VALIDATED":
            skip(f"Evidence is not validated (status: {d.get('evidence_status') or 'missing'}).")
            continue
        if itype is None:
            skip("No risk rule exists for this indicator type; review it manually.")
            continue
        if assertion == "hypothetical":
            skip("Hypothetical statement, not an observed warning.")
            continue
        if kb.indicator_types[itype]["value_kind"] == "signal":
            value: Optional[float] = 0 if assertion == "negated" else 1
        elif itype in NUMERIC_DOCUMENT_TYPES and assertion != "negated":
            value = d.get("value")
        else:
            skip("This indicator type cannot be taken from a document statement.")
            continue
        status = "needs_review" if (assertion == "uncertain" or d.get("requires_review")) else "extracted"
        indicators.append({**{k: d.get(k) for k in ("description", "document_id", "document_name", "page", "section",
                                                     "chunk_id", "extraction_confidence")},
                           "indicator_id": iid, "type": itype, "value": value, "status": status,
                           "section": d.get("source_location") or d.get("section"),
                           "evidence_excerpt": d.get("evidence_excerpt")})
        provenance[iid] = {"source_location": d.get("source_location"), "assertion": assertion,
                           "evidence_status": d.get("evidence_status"), "uncertainty": d.get("uncertainty")}
    return {"indicators": indicators, "excluded": excluded, "provenance": provenance}


def assess(data: Dict[str, Any], *, sources: Sequence[str] = SOURCES, **engine_kwargs: Any) -> Dict[str, Any]:
    """Assess one project from the shared input.  ``sources`` selects the experiment configuration:
    ``("metrics",)`` structured only, ``("documents",)`` documents only, both = combined."""
    errors = validate_input(data)
    if errors:
        raise AssessmentInputError(" ".join(errors))
    if not sources or set(sources) - set(SOURCES):
        raise AssessmentInputError(f"sources must be a non-empty subset of {SOURCES}.")
    kb = load_kb(extended=True)
    met = metric_indicators((data.get("project_metrics") or {}) if "metrics" in sources else {})
    doc = document_indicators((data.get("document_indicators") or []) if "documents" in sources else [])
    result = assess_project(data.get("project_context") or {}, met["indicators"] + doc["indicators"], kb=kb, **engine_kwargs)

    for f in result["findings"]:
        kinds, metrics_used = set(), []
        for ev in f["evidence"]:
            iid = ev["indicator_id"]
            if iid in met["provenance"]:
                kinds.add("metric")
                ev.update(source_type="metric", confidence=None, calculation=met["provenance"][iid]["calculation"])
                metrics_used += [m for m in met["provenance"][iid]["metrics"] if m not in metrics_used]
            else:
                kinds.add("document")
                ev.update(source_type="document", **doc["provenance"].get(iid, {}))
        f["source_label"] = "Combined" if len(kinds) == 2 else ("Metric-derived" if "metric" in kinds else "Document-derived")
        f["metrics_used"] = metrics_used
        confs = [e["confidence"] for e in f["evidence"] if e["source_type"] == "document" and e["confidence"] is not None]
        f["confidence"] = min(confs) if confs else None
        f["mitigation_status"] = "available" if f["recommendations"] else "UNAVAILABLE_REQUIRES_REVIEW"

    result.update(schema_version=SCHEMA_VERSION, project_id=str(data["project_id"]), assessment_id=str(data["assessment_id"]),
                  sources=list(sources), rules_version=kb.rules_version, excluded_indicators=doc["excluded"],
                  metric_analysis={"derived": list(met["provenance"].values()), "unavailable": met["unavailable"]})
    result["limitations"].append("Rules for document signals and operational metrics (bands, thresholds, SEI mappings) are "
                                 "proposed by the project and have not been approved or validated.")
    return result
