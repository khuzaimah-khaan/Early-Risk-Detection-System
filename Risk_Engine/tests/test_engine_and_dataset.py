import json
import pytest
from risk_engine import assess_project
from risk_engine.dataset_audit import label_reproduction, derived_fields, domain_validity, structure
from risk_engine.dataset_io import row_to_indicators
from conftest import ind, needs_dataset

FRONTEND_FIELDS = {"id", "title", "summary", "status", "level", "category", "sei_class", "sei_element", "sei_attribute", "sei_mapping_status",
                   "likelihood", "impact", "score", "confidence", "rationale", "potential_consequences", "contributing_factors", "evidence", "recommendations"}


def test_end_to_end_contract_and_json_serialisable():
    inds = [ind("i1", "ksloc", 140, page=3, section="2.1", chunk_id="c9", excerpt="about 140 KSLOC"),
            ind("i2", "requirements_change_count", 12), ind("i3", "defect_resolution_rate", 25),
            ind("i4", "team_size", 8)]
    res = assess_project({"methodology": "Scrum", "phase": "Design"}, inds, include_similarity=False)
    json.dumps(res)
    assert [f["risk_id"] for f in res["findings"]][:2] == ["R03", "R01"] or res["findings"][0]["level"] == "Critical"
    for f in res["findings"]:
        assert FRONTEND_FIELDS <= set(f)
    f = next(f for f in res["findings"] if f["risk_id"] == "R01")
    assert f["level"] == "Critical" and f["score"] == 16 and f["evidence"][0]["page"] == 3 and f["evidence"][0]["chunk_id"] == "c9"
    assert len(f["recommendations"]) == 3 and f["sei_mapping_status"] == "mapped_pending_review"
    r07 = next(f for f in res["findings"] if f["risk_id"] == "R07")
    assert r07["level"] == "Not assessed" and r07["score"] is None
    assert res["summary"]["by_level"]["Critical"] >= 2 and res["bands_approved"] is False and res["limitations"]
    assert any("schedule_pressure_index" in g for g in res["data_gaps"])


def test_empty_and_garbage_input_do_not_crash():
    res = assess_project(None, [], include_similarity=False)
    assert res["findings"] == [] and len(res["data_gaps"]) == 8
    res = assess_project({}, ["junk", {"type": "zzz"}, {"type": "ksloc", "value": "x"}], include_similarity=False)
    assert res["findings"] == [] and len(res["indicator_issues"]) >= 3


@needs_dataset
def test_similarity_included_and_degrades_gracefully(monkeypatch, df):
    res = assess_project({}, row_to_indicators(df.iloc[0]))
    assert res["historical_comparison"]["neighbours"][0]["similarity"] == 1.0
    res = assess_project({}, [ind("a", "ksloc", 10)])
    assert res["historical_comparison"] is None and "at least 3" in res["historical_comparison_note"]
    monkeypatch.setenv("RISK_ENGINE_DATASET", "/nonexistent.xlsx")
    res = assess_project({}, [ind("a", "ksloc", 10), ind("b", "product_complexity", 3), ind("c", "team_size", 5)])
    assert res["historical_comparison"] is None and "unavailable" in res["historical_comparison_note"]


def test_reviewer_input_and_approved_bands_flow_through():
    res = assess_project({}, [ind("a", "defect_resolution_rate", 20)], include_similarity=False,
                         reviewer_inputs={"R07": {"likelihood": 4, "reason": "backlog growing"}}, scoring_overrides={"bands": {"approved": True}})
    f = res["findings"][0]
    assert (f["score"], f["level"], f["level_status"], f["assessment_basis"]) == (12, "High", "approved", "reviewer_override")


# ------------------------------------------------ real-dataset verification
@needs_dataset
def test_dataset_structure_and_quality(df):
    s = structure(df)
    assert (s["rows"], s["columns"], s["missing_values_total"], s["duplicate_rows"]) == (1500, 15, 0, 0)
    assert s["label_counts"] == {"Low": 501, "Medium": 499, "High": 500} and domain_validity(df)["all_valid"]
    d = derived_fields(df)
    assert d["Duration_Months == ROUND(3.67 * Effort_PM^0.28 / SPI, 2)"]["exact_matches"] == 1500


@needs_dataset
def test_labels_fully_reproduced_from_six_features(df, calc):
    r = label_reproduction(df, calc)
    assert r["labels_reproduced"] == 1500 and r["overall_score_max_abs_diff_vs_workbook"] < 1e-9
    assert all(v == {"probability_mismatch_vs_workbook": 0, "impact_mismatch_vs_workbook": 0} for v in r["per_category_check_vs_workbook_sheet"].values())


@needs_dataset
def test_matcher_agrees_with_independent_pandas_rules_on_all_1500_rows(df):
    expect = {"R01": df.KSLOC >= 120, "R02": df.CPLX >= 4, "R03": df.Requirements_Change_Count >= 10,
              "R04": df.Schedule_Pressure_Index >= 1.8, "R05": df.Capability_Index == 1, "R06": df.Defect_Density >= 18,
              "R07": df.Defect_Resolution_Rate < 40, "R08": df.Defect_Trend == 3}
    for i, row in df.iterrows():
        res = assess_project({}, row_to_indicators(row), include_similarity=False)
        got = {f["risk_id"] for f in res["findings"]}
        want = {r for r, mask in expect.items() if mask.iloc[i]}
        assert got == want, (row.Project_ID, got, want)
        assert res["data_gaps"] == []
        for f in res["findings"]:      # fully evidenced dataset rows: scored unless no rule / unverified confirmation
            assert (f["assessment_status"] == "assessed") == (f["risk_id"] not in ("R07", "R08"))
