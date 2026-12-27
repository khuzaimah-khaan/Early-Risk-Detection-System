"""Indicator normalisation and risk matching (task: indicator_matcher.py).

Input  : extracted indicators (the shared contract, section 8 of the work plan)::

    {"indicator_id": "ind-1", "type": "ksloc", "value": 135.2, "unit": "KSLOC",
     "description": "...", "evidence_excerpt": "...", "document_id": "doc-7",
     "page": 4, "section": "2.1", "chunk_id": "c-12",
     "extraction_confidence": 0.9, "status": "extracted"}

Output : candidate risks with matched factors and evidence references.  The matcher
only applies the reviewed trigger rules in the knowledge base; it never scores.
Extraction confidence is carried along for the reviewer but is *not* a risk probability.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .knowledge_base import KnowledgeBase, load_kb

VALID_STATUSES = {"extracted", "confirmed", "needs_review", "missing_information", "rejected"}
USABLE_STATUSES = {"extracted", "confirmed", "needs_review"}


def _issue(code: str, message: str, indicator_id: Any = None, severity: str = "warning") -> Dict[str, Any]:
    return {"code": code, "severity": severity, "indicator_id": indicator_id, "message": message}


def _coerce_number(value: Any) -> Tuple[Optional[float], Optional[str]]:
    """Return (number, error_code).  Booleans, NaN/inf and non-numeric text are rejected."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, "missing"
    if isinstance(value, bool):
        return None, "not_numeric"
    if isinstance(value, (int, float)):
        num = float(value)
    elif isinstance(value, str):
        try:
            num = float(value.strip())
        except ValueError:
            return None, "not_numeric"
    else:
        return None, "not_numeric"
    if math.isnan(num) or math.isinf(num):
        return None, "not_numeric"
    return num, None


def normalize_indicator(raw: Dict[str, Any], kb: Optional[KnowledgeBase] = None, position: int = 0
                        ) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """Validate one raw indicator.  Returns ``(normalized | None, issues)``.

    ``None`` is returned for indicators that cannot be used at all (not a dict, unknown type,
    status ``rejected``).  Indicators with an unusable *value* are kept (``usable=False``) so
    they show up as data gaps instead of disappearing silently.
    """
    kb = kb or load_kb()
    issues: List[Dict[str, Any]] = []
    if not isinstance(raw, dict):
        return None, [_issue("invalid_indicator", f"Indicator #{position} is not an object.", severity="error")]
    iid = raw.get("indicator_id")
    if iid in (None, ""):
        iid = f"auto-{position}"
        issues.append(_issue("missing_indicator_id", f"Indicator #{position} has no indicator_id; '{iid}' assigned.", iid))
    iid = str(iid)

    itype = kb.resolve_indicator_type(raw.get("type"))
    if itype is None:
        return None, issues + [_issue("unknown_indicator_type", f"Indicator type '{raw.get('type')}' is not in the knowledge base.", iid, "error")]
    spec = kb.indicator_types[itype]

    status = raw.get("status") or "extracted"
    if status not in VALID_STATUSES:
        issues.append(_issue("invalid_status", f"Unknown status '{status}'; treated as needs_review.", iid))
        status = "needs_review"
    if status == "rejected":
        return None, issues + [_issue("indicator_rejected", "Indicator was rejected by a reviewer and is ignored.", iid, "info")]

    value, err = _coerce_number(raw.get("value"))
    if err == "missing":
        if status != "missing_information":
            issues.append(_issue("missing_value", "No value supplied; treated as missing_information.", iid))
            status = "missing_information"
    elif err == "not_numeric":
        issues.append(_issue("value_not_numeric", f"Value {raw.get('value')!r} is not numeric.", iid, "error"))
        value = None
        status = "needs_review"
    else:
        lo, hi = spec.get("valid_min"), spec.get("valid_max")
        if spec["value_kind"] == "integer" and value != int(value):
            issues.append(_issue("value_not_integer", f"{itype} must be a whole number; got {value}.", iid, "error"))
            value, status = None, "needs_review"
        elif (lo is not None and value < lo) or (hi is not None and value > hi):
            issues.append(_issue("value_out_of_range", f"{itype}={value:g} is outside the valid range [{lo}, {hi}].", iid, "error"))
            value, status = None, "needs_review"
        elif spec["value_kind"] == "integer":
            value = int(value)
    if status == "missing_information":
        value = None

    conf = raw.get("extraction_confidence")
    if conf is not None:
        c, cerr = _coerce_number(conf)
        if cerr or not 0 <= c <= 1:
            issues.append(_issue("confidence_out_of_range", f"extraction_confidence {conf!r} is not in [0, 1]; ignored.", iid))
            conf = None
        else:
            conf = c

    norm = {
        "indicator_id": iid, "type": itype, "name": spec["name"], "value": value,
        "unit": raw.get("unit") or spec.get("unit"), "description": raw.get("description"),
        "status": status, "extraction_confidence": conf,
        "evidence": {"document_id": raw.get("document_id"), "document_name": raw.get("document_name"),
                     "page": raw.get("page"), "section": raw.get("section"),
                     "chunk_id": raw.get("chunk_id"), "excerpt": raw.get("evidence_excerpt")},
        "usable": value is not None and status in USABLE_STATUSES,
    }
    return norm, issues


def normalize_indicators(raw_list: Iterable[Dict[str, Any]], kb: Optional[KnowledgeBase] = None
                         ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    kb = kb or load_kb()
    out, issues = [], []
    seen = set()
    for pos, raw in enumerate(raw_list or []):
        norm, iss = normalize_indicator(raw, kb, pos)
        issues += iss
        if norm is None:
            continue
        if norm["indicator_id"] in seen:
            issues.append(_issue("duplicate_indicator_id", f"Duplicate indicator_id '{norm['indicator_id']}'; later copy ignored.", norm["indicator_id"], "error"))
            continue
        seen.add(norm["indicator_id"])
        out.append(norm)
    return out, issues


def condition_holds(operator: str, threshold: Any, value: float) -> bool:
    if operator == ">=":
        return value >= threshold
    if operator == ">":
        return value > threshold
    if operator == "<=":
        return value <= threshold
    if operator == "<":
        return value < threshold
    if operator == "==":
        return value == threshold
    if operator == "outside":
        return value < threshold[0] or value > threshold[1]
    raise ValueError(f"Unsupported operator {operator!r}")


def _describe(factor: dict, value: Any) -> str:
    th = factor["threshold"]
    cond = f"outside [{th[0]}, {th[1]}]" if factor["operator"] == "outside" else f"{factor['operator']} {th:g}"
    return f"{factor['indicator_type']} = {value:g} ({cond})"


def _evidence_ref(ind: Dict[str, Any]) -> Dict[str, Any]:
    ev = ind["evidence"]
    return {"indicator_id": ind["indicator_id"], "indicator_type": ind["type"], "value": ind["value"],
            "document_id": ev["document_id"], "document_name": ev["document_name"], "page": ev["page"],
            "section": ev["section"], "chunk_id": ev["chunk_id"], "excerpt": ev["excerpt"],
            "extraction_confidence": ind["extraction_confidence"], "indicator_status": ind["status"]}


def _event_text(risk: dict, matched: list) -> str:
    """Do not repeat wording about the original trigger when only an added trigger matched."""
    if risk.get("trigger_event") and not any(m["role"] == "primary" for m in matched):
        return risk["trigger_event"]
    return risk["risk_event"]


def match_risks(indicators: Iterable[Dict[str, Any]], kb: Optional[KnowledgeBase] = None, *, normalized: bool = False
                ) -> Dict[str, Any]:
    """Match indicators to candidate risks.

    Returns ``{"candidates": [...], "data_gaps": [...], "issues": [...], "risks_evaluated": n}``.

    * A risk becomes a candidate when its *primary* factor's trigger holds.
    * *confirming* factors (e.g. R08's '2+ consecutive periods') must hold if supplied; if they
      are absent the candidate is kept but flagged for review.
    * *corroborating* factors only add to the contributing factors when they hold.
    * Conflicting values across documents never get resolved silently: they are flagged.
    """
    kb = kb or load_kb()
    if normalized:
        inds, issues = list(indicators), []
    else:
        inds, issues = normalize_indicators(indicators, kb)
    by_type: Dict[str, List[dict]] = defaultdict(list)
    for ind in inds:
        by_type[ind["type"]].append(ind)

    candidates, gaps = [], []
    for risk in kb.risks.values():
        primary = [f for f in risk["factors"] if f["role"] == "primary"]
        triggers = [f for f in risk["factors"] if f["role"] == "trigger"]      # any one of these is enough
        risk_gaps: List[dict] = []
        triggering: List[Tuple[dict, dict]] = []     # (factor, indicator)
        review: List[str] = []
        blocked = not primary
        for f in primary:
            instances = by_type.get(f["indicator_type"], [])
            usable = [i for i in instances if i["usable"]]
            if not instances:
                risk_gaps.append({"risk_id": risk["risk_id"], "title": risk["title"], "indicator_type": f["indicator_type"],
                             "reason": "indicator_not_supplied",
                             "message": f"No '{f['indicator_type']}' indicator was supplied, so '{risk['title']}' could not be evaluated."})
                blocked = True
                continue
            if not usable:
                risk_gaps.append({"risk_id": risk["risk_id"], "title": risk["title"], "indicator_type": f["indicator_type"],
                             "reason": "no_usable_value",
                             "message": f"'{f['indicator_type']}' was supplied without a usable value, so '{risk['title']}' could not be evaluated."})
                blocked = True
                continue
            hits = [i for i in usable if condition_holds(f["operator"], f["threshold"], i["value"])]
            if not hits:
                blocked = True            # evaluated, trigger not met -> not a candidate
                continue
            if len(hits) != len(usable):
                review.append(f"Conflicting '{f['indicator_type']}' values across indicators "
                              f"({', '.join(f'{i['indicator_id']}={i['value']:g}' for i in usable)}); only some meet the trigger.")
            triggering += [(f, i) for i in hits]
        if blocked:
            triggering = []
        alternative = [(f, i) for f in triggers for i in by_type.get(f["indicator_type"], [])
                       if i["usable"] and condition_holds(f["operator"], f["threshold"], i["value"])]
        if not triggering and not alternative:
            if any(by_type.get(f["indicator_type"]) for f in triggers):
                continue                          # evaluated through a trigger rule; not met
            if risk_gaps:
                gaps += risk_gaps
            elif triggers and not primary:
                types = [f["indicator_type"] for f in triggers]
                gaps.append({"risk_id": risk["risk_id"], "title": risk["title"], "indicator_type": types[0],
                             "reason": "indicator_not_supplied",
                             "message": f"No indicator for '{risk['title']}' was supplied (any of: {', '.join(types)})."})
            continue

        matched, evidence, factor_labels = [], [], []

        def add(factor: dict, ind: dict, role: str) -> None:
            matched.append({"factor_id": factor["factor_id"], "label": factor["label"], "role": role,
                            "operator_kind": "metric" if "bands" in factor or role != "trigger" else "signal",
                            "indicator_id": ind["indicator_id"], "indicator_type": ind["type"],
                            "observed_value": ind["value"], "unit": ind["unit"], "condition": _describe(factor, ind["value"])})
            evidence.append(_evidence_ref(ind))
            if factor["label"] not in factor_labels:
                factor_labels.append(factor["label"])

        for f, ind in triggering:
            add(f, ind, "primary")
            if ind["status"] == "needs_review":
                review.append(f"Indicator {ind['indicator_id']} is flagged needs_review.")

        measured = bool(triggering) or any("bands" in f for f, _ in alternative)
        notes: List[str] = []
        for f, ind in alternative:
            add(f, ind, "trigger")
            if ind["status"] == "needs_review":
                text = f"Indicator {ind['indicator_id']} is flagged needs_review."
                # a doubtful document statement must not withhold a score that rests on measured data
                (notes if measured and "bands" not in f else review).append(text)
        for f in triggers:
            if "bands" in f:
                continue
            for i in by_type.get(f["indicator_type"], []):
                if i["usable"] and i["value"] == 0:
                    review.append(f"Contradictory evidence: {i['indicator_id']} states that '{i['name'].lower()}' is not the case.")

        confirmed_missing = False
        for f in (x for x in risk["factors"] if x["role"] == "confirming" and triggering):
            usable = [i for i in by_type.get(f["indicator_type"], []) if i["usable"]]
            if not usable:
                confirmed_missing = True
                review.append(f"Unverified: '{f['label']}' could not be checked because no usable '{f['indicator_type']}' indicator was supplied.")
                continue
            hits = [i for i in usable if condition_holds(f["operator"], f["threshold"], i["value"])]
            if not hits:
                triggering = []           # trigger explicitly not met
                matched = [m for m in matched if m["role"] != "primary"]
                break
            for i in hits:
                add(f, i, "confirming")
        if not triggering and not alternative:
            continue
        for f in (x for x in risk["factors"] if x["role"] == "corroborating"):
            for i in (i for i in by_type.get(f["indicator_type"], []) if i["usable"]):
                if condition_holds(f["operator"], f["threshold"], i["value"]):
                    add(f, i, "corroborating")

        metric = risk["scoring"]["metric_indicator"]
        metric_values = [i for i in by_type.get(metric, []) if i["usable"]]
        candidates.append({
            "risk_id": risk["risk_id"], "title": risk["title"], "category_code": risk["category_code"],
            "category": risk["category"], "description": risk["description"], "risk_event": _event_text(risk, matched),
            "potential_impacts": list(risk["potential_impacts"]),
            "matched_factors": matched, "contributing_factors": factor_labels,
            "evidence_refs": evidence, "review_reasons": review, "corroboration_notes": notes,
            "confirmation_pending": confirmed_missing,
            "scoring_inputs": {"metric_indicator": metric,
                               "values": [{"indicator_id": i["indicator_id"], "value": i["value"]} for i in metric_values
                                          if any(i["indicator_id"] == t[1]["indicator_id"] for t in triggering)]} if metric else
                              {"metric_indicator": None, "values": []},
        })
    return {"candidates": candidates, "data_gaps": gaps, "issues": issues, "risks_evaluated": len(kb.risks)}
