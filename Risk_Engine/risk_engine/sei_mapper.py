"""SEI taxonomy lookup (task: sei_mapper.py).

Rules (from the team work plan): return only *verified taxonomy paths*; unknown
mappings return an explicit review status and never an invented value.

Status values (``sei_mapping_status``):
  ``mapped``                  taxonomy path exists AND the crosswalk entry is marked reviewed
  ``mapped_pending_review``   taxonomy path exists, but the crosswalk entry is an unreviewed proposal
  ``unverified_requires_review``  no mapping, or the stored path is not in the taxonomy
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from .knowledge_base import KnowledgeBase, load_kb, normalize_key

MAPPED = "mapped"
PENDING_REVIEW = "mapped_pending_review"
UNVERIFIED = "unverified_requires_review"
MAPPING_STATUSES = (MAPPED, PENDING_REVIEW, UNVERIFIED)


def _unverified(note: str) -> Dict[str, Any]:
    return {"sei_class": None, "sei_element": None, "sei_attribute": None, "sei_path": None,
            "sei_class_id": None, "sei_element_id": None, "sei_attribute_id": None,
            "sei_mapping_status": UNVERIFIED, "mapping_note": note,
            "taxonomy_verification": None}


def _result(rec: dict, status: str, note: str, kb: KnowledgeBase) -> Dict[str, Any]:
    return {"sei_class": rec["class"], "sei_element": rec["element"], "sei_attribute": rec["attribute"],
            "sei_path": f"{rec['class']} > {rec['element']} > {rec['attribute']}",
            "sei_class_id": rec["class_id"], "sei_element_id": rec["element_id"], "sei_attribute_id": rec["attribute_id"],
            "sei_mapping_status": status, "mapping_note": note,
            "taxonomy_verification": kb.taxonomy.get("verification_status")}


def is_valid_path(class_id: str, element_id: str, attribute_id: str, kb: Optional[KnowledgeBase] = None) -> bool:
    """True only if the (class, element, attribute) ids form a real path in the SEI taxonomy."""
    kb = kb or load_kb()
    rec = kb.sei_attribute_index().get(str(attribute_id))
    return bool(rec and rec["class_id"] == class_id and rec["element_id"] == element_id)


def lookup_path(sei_class: str, sei_element: str, sei_attribute: str, kb: Optional[KnowledgeBase] = None) -> Dict[str, Any]:
    """Resolve a path given by *names* (case/spacing-insensitive) against the verified taxonomy.

    A path that exists is returned with status ``mapped_pending_review`` (the caller
    supplied it; this function cannot know it was reviewed).  Anything else is
    ``unverified_requires_review``.
    """
    kb = kb or load_kb()
    want = tuple(normalize_key(x) for x in (sei_class, sei_element, sei_attribute))
    for rec in kb.sei_attribute_index().values():
        if (normalize_key(rec["class"]), normalize_key(rec["element"]), normalize_key(rec["attribute"])) == want:
            return _result(rec, PENDING_REVIEW, "Path exists in the SEI taxonomy; mapping to the risk not reviewed here.", kb)
    return _unverified(f"'{sei_class} > {sei_element} > {sei_attribute}' is not a path in the SEI taxonomy.")


def map_risk(risk_id: str, kb: Optional[KnowledgeBase] = None) -> Dict[str, Any]:
    """Return the SEI path for a knowledge-base risk, or an explicit review status."""
    kb = kb or load_kb()
    entry = kb.crosswalk.get(risk_id)
    if entry is None:
        return _unverified(f"No crosswalk entry for risk '{risk_id}'.")
    if not entry.get("attribute_id"):
        return _unverified(entry.get("mapping_note") or "No SEI mapping proposed for this risk.")
    rec = kb.sei_attribute_index().get(entry["attribute_id"])
    if rec is None or rec["class_id"] != entry.get("class_id") or rec["element_id"] != entry.get("element_id"):
        return _unverified(f"Crosswalk path for '{risk_id}' is not valid in the SEI taxonomy.")
    status = MAPPED if entry.get("reviewed") else PENDING_REVIEW
    note = entry.get("mapping_note") or ""
    if status == PENDING_REVIEW:
        note = (note + " " if note else "") + "(Proposed mapping; not yet reviewed.)"
    return _result(rec, status, note, kb)
