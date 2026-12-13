import pytest
from risk_engine.indicator_matcher import match_risks
from risk_engine.scoring_engine import (band_lookup, calculate_score, classify_score, get_config, likelihood_from_probability, score_candidate)
from conftest import ind, needs_dataset

CFG = get_config()


@pytest.mark.parametrize("score,level", [(1, "Low"), (4, "Low"), (5, "Medium"), (9, "Medium"), (10, "High"), (15, "High"), (16, "Critical"), (25, "Critical")])
def test_band_boundaries(score, level):
    assert classify_score(score, CFG) == level


def test_score_is_likelihood_times_impact_and_validates():
    assert calculate_score(4, 5) == 20
    for bad in [(0, 3), (6, 1), (2.5, 2), (True, 2), ("3", 2)]:
        with pytest.raises(ValueError):
            calculate_score(*bad)


@pytest.mark.parametrize("p,l", [(0.2, 1), (0.25, 2), (0.4, 2), (0.45, 3), (0.65, 4), (0.8, 4), (0.85, 5), (0.9, 5)])
def test_likelihood_bins(p, l):
    assert likelihood_from_probability(p, CFG) == l
    with pytest.raises(ValueError):
        likelihood_from_probability(0, CFG)


def _score(kb, inds, rid, cfg=CFG, override=None):
    c = next(c for c in match_risks(inds, kb)["candidates"] if c["risk_id"] == rid)
    return score_candidate(c, kb.risks[rid], cfg, override)


def test_critical_with_rationale_and_provisional_flag(kb):
    s = _score(kb, [ind("a", "schedule_pressure_index", 2.5)], "R04")
    assert (s["likelihood"], s["impact"], s["score"], s["risk_level"]) == (5, 4, 20, "Critical")
    assert s["level_status"] == "provisional" and s["bands_approved"] is False
    assert "5 x 4 = 20" in s["rationale"] and "PROVISIONAL" in s["rationale"]


def test_approved_bands_change_status(kb):
    cfg = get_config(kb, {"bands": {"approved": True}})
    s = _score(kb, [ind("a", "ksloc", 130)], "R01", cfg)
    assert s["level_status"] == "approved" and "approved bands" in s["rationale"]


def test_provisional_levels_can_be_disabled(kb):
    cfg = get_config(kb, {"allow_provisional_levels": False})
    s = _score(kb, [ind("a", "ksloc", 130)], "R01", cfg)
    assert s["risk_level"] == "Not assessed" and s["assessment_status"] == "requires_review" and s["score"] == 16


def test_low_confidence_withholds_score(kb):
    s = _score(kb, [ind("a", "ksloc", 130, conf=0.3)], "R01")
    assert s["risk_level"] == "Not assessed" and s["assessment_status"] == "requires_review" and s["score"] is None
    assert "below the minimum" in s["review_reasons"][0]


def test_confidence_never_changes_score(kb):
    a = _score(kb, [ind("a", "ksloc", 130, conf=0.5)], "R01")
    b = _score(kb, [ind("a", "ksloc", 130, conf=1.0)], "R01")
    assert a["score"] == b["score"] == 16


def test_missing_evidence_reference_requires_review(kb):
    s = _score(kb, [ind("a", "ksloc", 130, doc=None, excerpt=None)], "R01")
    assert s["assessment_status"] == "requires_review" and "no document reference" in s["review_reasons"][0]
    assert _score(kb, [{"indicator_id": "a", "type": "ksloc", "value": 130}], "R01")["assessment_status"] == "requires_review"


def test_risk_without_likelihood_rule_is_not_assessed_until_reviewer_supplies(kb):
    s = _score(kb, [ind("a", "defect_resolution_rate", 20)], "R07")
    assert s["assessment_status"] == "not_assessed" and s["score"] is None
    o = _score(kb, [ind("a", "defect_resolution_rate", 20)], "R07", override={"likelihood": 3, "reason": "reviewer judgement"})
    assert (o["likelihood"], o["impact"], o["score"], o["risk_level"]) == (3, 3, 9, "Medium") and o["assessment_basis"] == "reviewer_override"
    bad = _score(kb, [ind("a", "defect_resolution_rate", 20)], "R07", override={"likelihood": 9})
    assert bad["assessment_status"] == "requires_review" and bad["score"] is None


def test_conflicting_bands_require_review(kb):
    inds = [ind("a", "ksloc", 130, doc="d1"), ind("b", "ksloc", 10, doc="d2")]
    s = _score(kb, inds, "R01")
    assert s["assessment_status"] == "requires_review"


def test_unverified_confirmation_blocks_score(kb):
    s = _score(kb, [ind("a", "defect_trend", 3)], "R08")
    assert s["score"] is None


@needs_dataset
def test_band_rules_reproduce_workbook_probability_and_impact_for_all_1500_rows(kb, df, calc):
    cols = {"R01": ("KSLOC", "ProductSize"), "R02": ("CPLX", "Technology"), "R03": ("Requirements_Change_Count", "Customer"),
            "R04": ("Schedule_Pressure_Index", "Process"), "R05": ("Capability_Index", "Staff"), "R06": ("Defect_Density", "Quality")}
    m = df[["Project_ID"]].merge(calc, on="Project_ID")
    assert len(m) == 1500
    for rid, (col, name) in cols.items():
        bands = [band_lookup(kb.risks[rid], v) for v in df[col]]
        assert [b["probability"] for b in bands] == pytest.approx(list(m[f"Prob_{name}"]))
        assert [b["impact"] for b in bands] == list(m[f"Impact_{name}"])
