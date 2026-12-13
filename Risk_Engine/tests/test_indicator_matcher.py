import json
from pathlib import Path
import pytest
from risk_engine.indicator_matcher import match_risks, normalize_indicator, normalize_indicators
from risk_engine.evaluation_metrics import evaluate_matching
from conftest import ind

IDS = lambda res: sorted(c["risk_id"] for c in res["candidates"])


def test_known_inputs_give_expected_candidates():
    res = match_risks([ind("a", "ksloc", 130), ind("b", "SPI", 2.0), ind("c", "capability_index", 1)])
    assert IDS(res) == ["R01", "R04", "R05"]
    r01 = next(c for c in res["candidates"] if c["risk_id"] == "R01")
    assert r01["matched_factors"][0]["condition"] == "ksloc = 130 (>= 120)"
    assert r01["evidence_refs"][0]["document_id"] == "doc-1" and r01["evidence_refs"][0]["page"] == 1


@pytest.mark.parametrize("typ,below,at", [("ksloc", 119.99, 120), ("schedule_pressure_index", 1.79, 1.8), ("defect_density", 17.99, 18),
                                          ("requirements_change_count", 9, 10), ("product_complexity", 3, 4), ("defect_resolution_rate", 40, 39.99)])
def test_trigger_boundaries(typ, below, at):
    assert IDS(match_risks([ind("x", typ, below)])) == []
    assert len(IDS(match_risks([ind("x", typ, at)]))) == 1


def test_pilot_scenarios_all_match_expected():
    doc = json.loads((Path(__file__).parent / "fixtures" / "scenarios.json").read_text())
    exp, pred = {}, {}
    for s in doc["scenarios"]:
        inds = [ind(f"{s['id']}-{i}", t, v) for i, (t, v) in enumerate(s["indicators"].items())]
        exp[s["id"]], pred[s["id"]] = s["expected"], [c["risk_id"] for c in match_risks(inds)["candidates"]]
    # S6 includes R08 (trend=3, consecutive periods unverified -> kept but flagged)
    m = evaluate_matching(exp, pred)
    assert m["precision"] == 1.0 and m["recall"] == 1.0 and m["exact_scenarios"] == len(exp), m["per_scenario"]


def test_missing_primary_indicator_is_data_gap_not_candidate():
    res = match_risks([ind("a", "ksloc", 50)])
    assert any(g["risk_id"] == "R04" and g["reason"] == "indicator_not_supplied" for g in res["data_gaps"])
    assert res["candidates"] == []


def test_missing_value_and_invalid_values_are_gaps_with_issues():
    res = match_risks([ind("a", "ksloc", None, status="missing_information"), ind("b", "capability_index", 7),
                       ind("c", "schedule_pressure_index", "abc"), ind("d", "team_size", 4.5)])
    codes = {i["code"] for i in res["issues"]}
    assert {"value_out_of_range", "value_not_numeric", "value_not_integer"} <= codes
    reasons = {(g["risk_id"], g["reason"]) for g in res["data_gaps"]}
    assert ("R01", "no_usable_value") in reasons and ("R05", "no_usable_value") in reasons


def test_normalisation_cases():
    n, _ = normalize_indicator(ind("a", "KSLOC", "135.5"))
    assert n["value"] == 135.5 and n["type"] == "ksloc"
    assert normalize_indicator(ind("a", "ksloc", True))[0]["value"] is None
    assert normalize_indicator(ind("a", "ksloc", float("nan")))[0]["value"] is None
    assert normalize_indicator(ind("a", "ksloc", 5, status="rejected"))[0] is None
    assert normalize_indicator(ind("a", "not_a_type", 5))[0] is None
    assert normalize_indicator("junk")[0] is None
    n, iss = normalize_indicator(ind("a", "ksloc", 5, conf=1.7))
    assert n["extraction_confidence"] is None and iss[0]["code"] == "confidence_out_of_range"
    out, iss = normalize_indicators([ind("a", "ksloc", 5), ind("a", "ksloc", 6)])
    assert len(out) == 1 and any(i["code"] == "duplicate_indicator_id" for i in iss)


def test_conflicting_values_are_flagged_not_resolved():
    res = match_risks([ind("a", "ksloc", 150, doc="d1"), ind("b", "ksloc", 50, doc="d2")])
    c = res["candidates"][0]
    assert c["risk_id"] == "R01" and any("Conflicting" in r for r in c["review_reasons"])


def test_needs_review_indicator_flags_candidate():
    c = match_risks([ind("a", "ksloc", 150, status="needs_review")])["candidates"][0]
    assert any("needs_review" in r for r in c["review_reasons"])


def test_r08_consecutive_period_logic():
    base = ind("t", "defect_trend", 3)
    unverified = match_risks([base])["candidates"][0]
    assert unverified["confirmation_pending"] and any("Unverified" in r for r in unverified["review_reasons"])
    confirmed = match_risks([base, ind("p", "defect_increase_consecutive_periods", 2)])["candidates"][0]
    assert not confirmed["confirmation_pending"] and confirmed["review_reasons"] == []
    assert match_risks([base, ind("p", "defect_increase_consecutive_periods", 1)])["candidates"] == []


def test_corroborating_factor_only_added_when_it_holds():
    with_team = match_risks([ind("c", "capability_index", 1), ind("t", "team_size", 12)])["candidates"][0]
    assert any(m["role"] == "corroborating" for m in with_team["matched_factors"])
    without = match_risks([ind("c", "capability_index", 1), ind("t", "team_size", 7)])["candidates"][0]
    assert all(m["role"] == "primary" for m in without["matched_factors"])
