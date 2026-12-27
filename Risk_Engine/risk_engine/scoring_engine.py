"""Configurable 1-5 likelihood x impact scoring (task: scoring_engine.py).

score = likelihood x impact (both 1-5).  Likelihood and impact come from the *workbook band
rules* stored in the knowledge base (``band_lookup``), converted to the 1-5 scale by the
settings in ``data/scoring_config.json``.  Everything configurable lives in that file:

* ``likelihood_from_probability.edges``  - probability -> likelihood bins (PROPOSED, unapproved)
* ``impact_map``                         - workbook impact 1-4 -> impact 1-5
* ``bands``                              - Low/Medium/High/Critical ranges; ``approved`` stays false until
                                           the team/supervisor approve them
* ``evidence``                           - minimum extraction confidence / evidence-reference requirement

Insufficient evidence -> ``Not assessed`` (numbers withheld) with status ``requires_review``;
risks without a defined likelihood rule -> ``Not assessed`` with status ``not_assessed``.
Extraction confidence only gates review; it never changes the score.
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

from .knowledge_base import KnowledgeBase, load_kb

NOT_ASSESSED = "Not assessed"
STATUS_ASSESSED = "assessed"
STATUS_REQUIRES_REVIEW = "requires_review"
STATUS_NOT_ASSESSED = "not_assessed"


def get_config(kb: Optional[KnowledgeBase] = None, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Return a deep copy of the scoring config, optionally with nested ``overrides`` merged in."""
    cfg = copy.deepcopy((kb or load_kb()).scoring_config)

    def merge(dst: dict, src: dict) -> None:
        for k, v in src.items():
            if isinstance(v, dict) and isinstance(dst.get(k), dict):
                merge(dst[k], v)
            else:
                dst[k] = v
    if overrides:
        merge(cfg, overrides)
    return cfg


def band_lookup(risk: Dict[str, Any], value: Optional[float]) -> Optional[Dict[str, Any]]:
    """Return the workbook band (probability, impact, label, index) a metric value falls in, else None.

    Bands are ``[lower, upper)``; ``None`` means open-ended - the same strict '<' boundaries as the
    workbook's IF() formulas.
    """
    bands = (risk.get("scoring") or {}).get("bands")
    if not bands or value is None:
        return None
    for idx, b in enumerate(bands):
        if (b["lower"] is None or value >= b["lower"]) and (b["upper"] is None or value < b["upper"]):
            return {**b, "index": idx}
    return None


def likelihood_from_probability(p: float, cfg: Dict[str, Any]) -> int:
    edges = cfg["likelihood_from_probability"]["edges"]
    if not 0 < p <= 1:
        raise ValueError(f"probability must be in (0, 1], got {p}")
    return 1 + sum(round(p, 9) > e for e in edges)


def impact_from_source(level: int, cfg: Dict[str, Any]) -> int:
    try:
        return int(cfg["impact_map"][str(int(level))])
    except (KeyError, ValueError, TypeError):
        raise ValueError(f"No impact mapping configured for source impact level {level!r}")


def calculate_score(likelihood: int, impact: int, cfg: Optional[Dict[str, Any]] = None) -> int:
    """score = likelihood x impact, both whole numbers on the configured scale (default 1-5)."""
    lo, hi = ((cfg or {}).get("scale") or {"min": 1, "max": 5}).values()
    for name, v in (("likelihood", likelihood), ("impact", impact)):
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise ValueError(f"{name} must be an integer in [{lo}, {hi}], got {v!r}")
    return likelihood * impact


def classify_score(score: int, cfg: Dict[str, Any]) -> str:
    """Map a 1-25 score to Low / Medium / High / Critical using the configured ranges."""
    for r in cfg["bands"]["ranges"]:
        if r["min"] <= score <= r["max"]:
            return r["label"]
    raise ValueError(f"score {score} is outside the configured bands")


def evidence_review_reasons(candidate: Dict[str, Any], cfg: Dict[str, Any]) -> List[str]:
    """Reasons the supporting evidence is insufficient for assigning a score."""
    reasons = list(candidate.get("review_reasons", []))
    ev_cfg = cfg["evidence"]
    refs = candidate.get("evidence_refs", [])
    primary_ids = {m["indicator_id"] for m in candidate["matched_factors"] if m["role"] == "primary"}
    if not primary_ids:                          # trigger-only candidate: gate the indicators the score rests on
        hits = [m for m in candidate["matched_factors"] if m["role"] == "trigger"]
        measured = [m for m in hits if m["operator_kind"] == "metric"]
        primary_ids = {m["indicator_id"] for m in (measured or hits)}
    for ref in (r for r in refs if r["indicator_id"] in primary_ids):
        if ev_cfg.get("require_evidence_reference", True) and not (ref.get("document_id") and ref.get("excerpt")):
            reasons.append(f"Indicator {ref['indicator_id']} has no document reference and/or evidence excerpt.")
        conf = ref.get("extraction_confidence")
        if conf is None:
            reasons.append(f"Indicator {ref['indicator_id']} has no extraction confidence.")
        elif conf < ev_cfg["min_extraction_confidence"]:
            reasons.append(f"Indicator {ref['indicator_id']} extraction confidence {conf:.2f} is below the minimum "
                           f"{ev_cfg['min_extraction_confidence']:.2f}.")
    return list(dict.fromkeys(reasons))


def _result(cfg: Dict[str, Any], **kw: Any) -> Dict[str, Any]:
    base = {"likelihood": None, "impact": None, "score": None, "risk_level": NOT_ASSESSED, "level_status": None,
            "assessment_status": STATUS_NOT_ASSESSED, "review_reasons": [], "rationale": "",
            "assessment_basis": None, "scoring_inputs": {},
            "scoring_rule_version": cfg["scoring_rule_version"], "bands_approved": bool(cfg["bands"]["approved"])}
    base.update(kw)
    return base


def score_candidate(candidate: Dict[str, Any], risk: Dict[str, Any], cfg: Optional[Dict[str, Any]] = None,
                    override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Score one candidate risk.

    ``override`` (optional) = ``{"likelihood": 1-5, "impact": 1-5 (optional), "reason": str}`` entered by a
    reviewer; it is the only way to score a risk whose likelihood the source rules do not define.
    """
    cfg = cfg or get_config()
    reasons = evidence_review_reasons(candidate, cfg)
    scoring = risk["scoring"]
    title = risk["title"]

    # ---- 1. determine likelihood / impact ---------------------------------------------------
    inputs: Dict[str, Any] = {"metric_indicator": scoring["metric_indicator"]}
    if override:
        try:
            lik = int(override["likelihood"])
            imp = int(override["impact"]) if override.get("impact") is not None else impact_from_source(scoring["rmmm_impact"], cfg)
            calculate_score(lik, imp, cfg)
        except (KeyError, ValueError, TypeError) as exc:
            return _result(cfg, assessment_status=STATUS_REQUIRES_REVIEW, review_reasons=reasons + [f"Invalid reviewer override: {exc}"],
                           rationale=f"{title}: the reviewer override is invalid, so no score was assigned.")
        basis = "reviewer_override"
        inputs.update(override_reason=override.get("reason"), source_impact_level=scoring["rmmm_impact"])
        explain = f"likelihood {lik} and impact {imp} were set by a reviewer" + (f" ({override['reason']})" if override.get("reason") else "")
    elif not any(m["role"] == "primary" for m in candidate["matched_factors"]) and any(
            m["role"] == "trigger" for m in candidate["matched_factors"]):
        rules = {f["factor_id"]: f for f in risk["factors"]}
        rated = []
        for m in candidate["matched_factors"]:
            b = band_lookup({"scoring": {"bands": rules[m["factor_id"]].get("bands")}}, m["observed_value"])
            if m["role"] == "trigger" and b:
                rated.append((b["likelihood"] * b["impact"], b, m))
        if not rated:
            return _result(cfg, assessment_status=STATUS_REQUIRES_REVIEW, assessment_basis="document_signal", scoring_inputs=inputs,
                           review_reasons=reasons + ["Only document statements support this risk; a reviewer must rate likelihood and impact."],
                           rationale=f"{title}: documents report a warning signal but no measured value supports a likelihood or "
                                     "impact, so no score was assigned.")
        _, band, m = max(rated, key=lambda r: r[0])
        lik, imp, basis = band["likelihood"], band["impact"], "operational_bands"
        inputs = {"metric_indicator": m["indicator_type"], "observed_values": [m["observed_value"]], "band": band["label"]}
        explain = (f"{m['indicator_type']} = {m['observed_value']:g} falls in proposed band '{band['label']}' -> "
                   f"likelihood {lik}, impact {imp}" + (" (highest of the matched metric rules)" if len(rated) > 1 else ""))
    elif scoring["likelihood_basis"] in ("none_defined", "operational_bands"):
        return _result(cfg, assessment_status=STATUS_NOT_ASSESSED, review_reasons=reasons + ["No likelihood rule is defined for this risk."],
                       assessment_basis="none", scoring_inputs=inputs,
                       rationale=f"{title}: the source workbook defines an impact ({scoring['rmmm_impact']}) but no probability rule for this risk, "
                                 "so a likelihood cannot be derived. A reviewer must supply it.")
    else:
        values = [v["value"] for v in candidate["scoring_inputs"]["values"]]
        bands = {band_lookup(risk, v)["index"] for v in values if band_lookup(risk, v)}
        if not values or not bands:
            return _result(cfg, assessment_status=STATUS_REQUIRES_REVIEW, review_reasons=reasons + ["No usable metric value to place in a band."],
                           assessment_basis="band_table", scoring_inputs=inputs,
                           rationale=f"{title}: no usable metric value was available, so no score was assigned.")
        if len(bands) > 1:
            reasons.append("Conflicting values fall into different scoring bands: " + ", ".join(f"{v:g}" for v in values) + ".")
        band = band_lookup(risk, values[0])
        lik = likelihood_from_probability(band["probability"], cfg)
        imp = impact_from_source(band["impact"], cfg)
        basis = "band_table"
        inputs.update(observed_values=values, band=band["label"], band_probability=band["probability"], source_impact_level=band["impact"])
        explain = (f"{scoring['metric_indicator']} = {values[0]:g} falls in band '{band['label']}' (workbook probability "
                   f"{band['probability']:g}, impact level {band['impact']}) -> likelihood {lik}, impact {imp}")

    # ---- 2. evidence gate -------------------------------------------------------------------
    if reasons:
        return _result(cfg, assessment_status=STATUS_REQUIRES_REVIEW, review_reasons=reasons, assessment_basis=basis, scoring_inputs=inputs,
                       rationale=f"{title}: evidence is insufficient to assign a score ({'; '.join(reasons)}) Score withheld until reviewed.")

    # ---- 3. score + level ------------------------------------------------------------------
    score = calculate_score(lik, imp, cfg)
    level = classify_score(score, cfg)
    approved = bool(cfg["bands"]["approved"])
    if not approved and not cfg.get("allow_provisional_levels", True):
        return _result(cfg, likelihood=lik, impact=imp, score=score, assessment_status=STATUS_REQUIRES_REVIEW, assessment_basis=basis,
                       scoring_inputs=inputs, review_reasons=["Severity bands are not approved yet, and provisional levels are disabled."],
                       rationale=f"{title}: {explain}; score = {lik} x {imp} = {score}. Severity level withheld until the bands are approved.")
    status_txt = "approved bands" if approved else "PROVISIONAL bands (not yet approved)"
    return _result(cfg, likelihood=lik, impact=imp, score=score, risk_level=level,
                   level_status="approved" if approved else "provisional", assessment_status=STATUS_ASSESSED,
                   assessment_basis=basis, scoring_inputs=inputs, review_reasons=[],
                   rationale=f"{title}: {explain}; score = {lik} x {imp} = {score} -> {level} ({status_txt}).")
