"""Stable entry point for the backend (task: tests and backend handoff).

    from risk_engine import assess_project
    result = assess_project(project, indicators)

The function is pure Python, framework-free and returns JSON-serialisable dicts, so FastAPI can
return the result directly.  Finding field names follow the frontend's ``RiskFinding`` type
(``Frontend/src/types.ts``) and add the shared-contract fields (risk_event, scoring_rule_version, ...).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import __version__
from .historical_similarity import (SimilarityError, build_reference, compare_project, indicators_to_features)
from .indicator_matcher import match_risks, normalize_indicators
from .knowledge_base import KnowledgeBase, load_kb
from .mitigation_retriever import get_mitigations
from .scoring_engine import NOT_ASSESSED, calculate_score, classify_score, get_config, score_candidate
from .sei_mapper import map_risk

LEVEL_ORDER = ["Critical", "High", "Medium", "Low", "Not assessed"]
LIMITATIONS = [
    "Risk findings are candidate risks produced by reviewed rules; each must be confirmed by a human reviewer.",
    "Likelihood/impact come from rule bands in the project workbook, converted to a 1-5 scale by proposed (unapproved) settings.",
    "Severity bands (Low/Medium/High/Critical) are proposed and provisional until approved by the team/supervisor.",
    "SEI mappings are proposals until reviewed; unmapped risks are reported as unverified.",
    "Historical similarity is descriptive only; the reference dataset is rule-derived synthetic data, not observed project outcomes, "
    "and similarity is not a failure probability.",
    "Extraction confidence is used only to gate review; it is not a risk probability.",
]


def _finding(cand: Dict[str, Any], risk: Dict[str, Any], assessment: Dict[str, Any], kb: KnowledgeBase,
             project: Dict[str, Any]) -> Dict[str, Any]:
    sei = map_risk(cand["risk_id"], kb)
    factor_ids = [m["factor_id"] for m in cand["matched_factors"] if m["role"] == "primary"]
    mits = get_mitigations(cand["risk_id"], factor_ids=factor_ids, phase=project.get("phase"),
                           methodology=project.get("methodology"), kb=kb)
    confs = [r["extraction_confidence"] for r in cand["evidence_refs"] if r["extraction_confidence"] is not None]
    evidence = [{"id": f"{cand['risk_id']}-ev{i + 1}", "indicator_id": r["indicator_id"], "document_id": r["document_id"],
                 "document_name": r["document_name"] or r["document_id"], "page": r["page"], "section": r["section"],
                 "chunk_id": r["chunk_id"], "excerpt": r["excerpt"], "confidence": r["extraction_confidence"],
                 "status": r["indicator_status"]} for i, r in enumerate(cand["evidence_refs"])]
    recs = [{"id": m["action_id"], "title": f"{m['kind'].capitalize()}: {cand['title']}", "description": m["action_text"],
             "kind": m["kind"], "linked_risk_id": m["risk_id"], "linked_factor_ids": m["linked_factor_ids"],
             "why_recommended": f"Linked to the matched factor(s): {', '.join(cand['contributing_factors'])}.",
             "monitoring_metric": m["monitoring_indicator"], "applicability_status": m["applicability_status"],
             "sources": [{"title": f"{m['source']['document']} > {m['source']['sheet']} > {m['source']['row']}",
                          "source_type": "project knowledge base (Pressman RMMM)"}]} for m in mits]
    status = {"assessed": "candidate_assessed", "requires_review": "requires_review", "not_assessed": "not_assessed"}[assessment["assessment_status"]]
    return {
        "id": cand["risk_id"], "risk_id": cand["risk_id"], "title": cand["title"], "summary": cand["risk_event"],
        "risk_event": cand["risk_event"], "category": cand["category"], "category_code": cand["category_code"],
        "status": status, "assessment_status": assessment["assessment_status"],
        "level": assessment["risk_level"], "risk_level": assessment["risk_level"], "level_status": assessment["level_status"],
        "likelihood": assessment["likelihood"], "impact": assessment["impact"], "score": assessment["score"],
        "confidence": min(confs) if confs else None,
        "rationale": assessment["rationale"], "review_reasons": assessment["review_reasons"],
        "assessment_basis": assessment["assessment_basis"], "scoring_inputs": assessment["scoring_inputs"],
        "scoring_rule_version": assessment["scoring_rule_version"], "bands_approved": assessment["bands_approved"],
        "sei_class": sei["sei_class"], "sei_element": sei["sei_element"], "sei_attribute": sei["sei_attribute"],
        "sei_path": sei["sei_path"], "sei_mapping_status": sei["sei_mapping_status"], "sei_mapping_note": sei["mapping_note"],
        "potential_consequences": cand["potential_impacts"], "potential_impacts": cand["potential_impacts"],
        "contributing_factors": cand["contributing_factors"], "matched_factors": cand["matched_factors"],
        "evidence": evidence, "recommendations": recs,
        "corroboration_notes": cand.get("corroboration_notes", []),
    }


def apply_reviewer_scores(finding: Dict[str, Any], likelihood: int, impact: int, reason: str = "",
                          cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Return a copy of ``finding`` rated by a human reviewer.  Scoring stays inside the engine."""
    cfg = cfg or get_config()
    score = calculate_score(likelihood, impact, cfg)
    level = classify_score(score, cfg)
    approved = bool(cfg["bands"]["approved"])
    note = f" ({reason})" if reason else ""
    return {**finding, "likelihood": likelihood, "impact": impact, "score": score, "level": level, "risk_level": level,
            "level_status": "approved" if approved else "provisional", "assessment_status": "assessed",
            "status": "candidate_assessed", "assessment_basis": "reviewer_override",
            "rationale": f"{finding['title']}: likelihood {likelihood} and impact {impact} were set by a human reviewer{note}; "
                         f"score = {likelihood} x {impact} = {score} -> {level}."}


def assess_project(project: Optional[Dict[str, Any]], indicators: List[Dict[str, Any]], *,
                   kb: Optional[KnowledgeBase] = None, scoring_overrides: Optional[Dict[str, Any]] = None,
                   reviewer_inputs: Optional[Dict[str, Dict[str, Any]]] = None,
                   include_similarity: bool = True, reference: Optional[Dict[str, Any]] = None,
                   similarity_k: int = 5) -> Dict[str, Any]:
    """Run the full engine on one project.

    :param project: ``{"methodology": ..., "phase": ...}`` (used only to filter mitigation applicability)
    :param indicators: extracted indicators (see ``indicator_matcher``)
    :param scoring_overrides: nested overrides of ``scoring_config.json`` (e.g. approve the bands)
    :param reviewer_inputs: ``{risk_id: {"likelihood": 3, "impact": 3, "reason": "..."}}`` reviewer-supplied scores
    :param include_similarity: add the descriptive historical comparison (needs the dataset workbook)
    """
    kb = kb or load_kb()
    project = project or {}
    cfg = get_config(kb, scoring_overrides)
    norm, norm_issues = normalize_indicators(indicators, kb)
    matched = match_risks(norm, kb, normalized=True)

    findings = []
    for cand in matched["candidates"]:
        risk = kb.risks[cand["risk_id"]]
        a = score_candidate(cand, risk, cfg, (reviewer_inputs or {}).get(cand["risk_id"]))
        findings.append(_finding(cand, risk, a, kb, project))
    findings.sort(key=lambda f: (LEVEL_ORDER.index(f["level"]) if f["level"] in LEVEL_ORDER else 99, -(f["score"] or 0), f["risk_id"]))

    counts = {lvl: 0 for lvl in LEVEL_ORDER}
    for f in findings:
        counts[f["level"]] += 1
    data_gaps = [g["message"] for g in matched["data_gaps"]]

    historical, hist_note = None, None
    if include_similarity:
        fe = indicators_to_features(norm, kb)
        try:
            historical = compare_project(fe["features"], reference, k=similarity_k)
            if fe["conflicts"]:
                historical["excluded_conflicting_features"] = fe["conflicts"]
        except SimilarityError as exc:
            hist_note = f"Historical comparison not run: {exc}"
        except Exception as exc:  # dataset missing/unreadable must not break the assessment
            hist_note = f"Historical comparison unavailable: {exc}"

    return {
        "engine_version": __version__, "kb_version": kb.kb_version, "scoring_rule_version": cfg["scoring_rule_version"],
        "bands_approved": bool(cfg["bands"]["approved"]),
        "summary": {"findings": len(findings), "by_level": counts,
                    "requires_review": sum(f["assessment_status"] != "assessed" for f in findings),
                    "risks_evaluated": matched["risks_evaluated"], "risks_with_data_gaps": len({g["risk_id"] for g in matched["data_gaps"]})},
        "findings": findings, "data_gaps": data_gaps, "data_gap_details": matched["data_gaps"],
        "indicator_issues": norm_issues + matched["issues"], "limitations": list(LIMITATIONS),
        "historical_comparison": historical, "historical_comparison_note": hist_note,
    }
