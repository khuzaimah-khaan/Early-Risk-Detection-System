"""Retrieve reviewed mitigation / monitoring / management actions (task: mitigation_retriever.py).

Only actions that exist in the knowledge base (taken from the workbook's RMMM table) are returned.
Nothing is generated.  Filtering by ``phase`` / ``methodology`` applies only to actions that carry
that metadata; actions without it are kept and flagged ``applicability_status = "unspecified"``.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from .knowledge_base import KnowledgeBase, load_kb, normalize_key

KINDS = ("mitigation", "monitoring", "management")


def _allowed(values: Optional[List[str]], wanted: Optional[str]) -> Optional[bool]:
    """True/False if metadata exists and a filter value is given; None when the filter cannot be applied."""
    if not values or not wanted:
        return None
    return normalize_key(wanted) in {normalize_key(v) for v in values}


def get_mitigations(risk_id: str, *, factor_ids: Optional[Iterable[str]] = None, phase: Optional[str] = None,
                    methodology: Optional[str] = None, kinds: Optional[Iterable[str]] = None,
                    kb: Optional[KnowledgeBase] = None) -> List[Dict[str, Any]]:
    """Return the reviewed actions linked to ``risk_id`` (empty list for unknown risks).

    * ``factor_ids``: keep actions linked to at least one of these factors.
    * ``phase`` / ``methodology``: drop an action only when it declares applicable phases /
      methodologies that do not include the given value.
    * ``kinds``: restrict to a subset of ``mitigation`` / ``monitoring`` / ``management``.
    """
    kb = kb or load_kb()
    risk = kb.risks.get(risk_id)
    if risk is None:
        return []
    wanted_factors = set(factor_ids) if factor_ids else None
    wanted_kinds = set(kinds) if kinds else None
    out: List[Dict[str, Any]] = []
    for mid in risk["mitigation_ids"]:
        m = kb.mitigations[mid]
        if wanted_kinds and m["kind"] not in wanted_kinds:
            continue
        if wanted_factors is not None and not wanted_factors.intersection(m.get("linked_factor_ids", [])):
            continue
        phase_ok = _allowed(m.get("applicable_phases"), phase)
        meth_ok = _allowed(m.get("applicable_methodologies"), methodology)
        if phase_ok is False or meth_ok is False:
            continue
        has_meta = bool(m.get("applicable_phases") or m.get("applicable_methodologies"))
        out.append({
            "action_id": m["action_id"], "risk_id": risk_id, "linked_factor_ids": list(m.get("linked_factor_ids", [])),
            "kind": m["kind"], "action_text": m["text"], "monitoring_indicator": m.get("monitoring_indicator"),
            "applicability": {"phases": m.get("applicable_phases"), "methodologies": m.get("applicable_methodologies")},
            "applicability_status": "matched" if has_meta and (phase_ok or meth_ok) else ("unspecified" if not has_meta else "not_filtered"),
            "applicability_note": m.get("applicability_note"), "source": m["source"], "review_status": m.get("review_status"),
        })
    return out


def get_monitoring_indicators(risk_id: str, kb: Optional[KnowledgeBase] = None) -> List[str]:
    """Distinct monitoring triggers recorded for a risk."""
    seen: List[str] = []
    for m in get_mitigations(risk_id, kb=kb):
        if m["monitoring_indicator"] and m["monitoring_indicator"] not in seen:
            seen.append(m["monitoring_indicator"])
    return seen
