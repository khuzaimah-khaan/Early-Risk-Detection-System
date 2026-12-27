"""Shared input contract, operational metric rules, document signals and combined assessment."""
import pytest

from risk_engine import AssessmentInputError, SCHEMA_VERSION, apply_reviewer_scores, assess
from risk_engine.evaluation_metrics import evaluate_matching
from risk_engine.knowledge_base import load_kb
from risk_engine.unified import metric_indicators


def signal(iid, typ, assertion="observed", status="VALIDATED", conf=0.9, **kw):
    return {"indicator_id": iid, "type": typ, "assertion": assertion, "evidence_status": status,
            "extraction_confidence": conf, "document_id": "1", "document_name": "status.pdf",
            "source_location": "Page 1", "page": 1, "evidence_excerpt": "a validated excerpt", **kw}


def run(metrics=None, docs=None, **kw):
    return assess({"schema_version": SCHEMA_VERSION, "project_id": "p", "assessment_id": "a",
                   "project_context": {}, "project_metrics": metrics or {}, "document_indicators": docs or []},
                  include_similarity=False, **kw)


def by_id(res):
    return {f["risk_id"]: f for f in res["findings"]}


def test_extended_rules_do_not_change_the_base_knowledge_base():
    assert len(load_kb().risks) == 8 and len(load_kb(extended=True).risks) == 12


def test_overdue_ratio_scores_schedule_delay_from_metrics():
    f = by_id(run({"planned_tasks": 20, "overdue_tasks": 6}))["R09"]
    assert (f["likelihood"], f["impact"], f["score"], f["level"]) == (4, 4, 16, "Critical")
    assert f["source_label"] == "Metric-derived"
    assert {m["name"] for m in f["metrics_used"]} == {"planned_tasks", "overdue_tasks"}
    assert f["mitigation_status"] == "UNAVAILABLE_REQUIRES_REVIEW" and f["recommendations"] == []


@pytest.mark.parametrize("overdue,found", [(1, False), (2, True)])
def test_overdue_threshold_boundary(overdue, found):
    assert ("R09" in by_id(run({"planned_tasks": 20, "overdue_tasks": overdue}))) is found


def test_missing_metric_is_not_zero():
    out = metric_indicators({"overdue_tasks": 6, "planned_tasks": None})
    assert not [i for i in out["indicators"] if i["type"] == "overdue_task_ratio"]
    assert out["unavailable"][0]["reason"] == "Missing planned_tasks."
    assert metric_indicators({"open_defects": None})["indicators"] == []


def test_impossible_ratio_is_reported_not_scored():
    res = run({"planned_tasks": 2, "overdue_tasks": 6})
    assert res["findings"] == [] and res["metric_analysis"]["unavailable"]


@pytest.mark.parametrize("bad", [{"overdue_tasks": -1}, {"overdue_tasks": 1.5}, {"actual_progress_pct": 101},
                                 {"nonsense": 1}, {"overdue_tasks": True}])
def test_invalid_metrics_rejected(bad):
    with pytest.raises(AssessmentInputError):
        run(bad)


def test_document_only_signal_needs_reviewer_rating():
    f = by_id(run(docs=[signal("I1", "unapproved_requirements")]))["R03"]
    assert f["source_label"] == "Document-derived" and f["level"] == "Not assessed" and f["score"] is None
    assert f["assessment_status"] == "requires_review" and f["confidence"] == 0.9
    assert f["sei_attribute"] == "Stability" and f["sei_mapping_status"] == "mapped_pending_review"
    assert f["recommendations"]                         # workbook RMMM actions for R03


def test_combined_keeps_both_sources_and_scores_from_metrics():
    f = by_id(run({"planned_tasks": 20, "overdue_tasks": 6}, [signal("I1", "schedule_delay_reported")]))["R09"]
    assert f["source_label"] == "Combined" and f["score"] == 16
    assert {e["source_type"] for e in f["evidence"]} == {"metric", "document"}


def test_low_confidence_signal_does_not_withhold_a_measured_score():
    f = by_id(run({"planned_tasks": 20, "overdue_tasks": 6}, [signal("I1", "schedule_delay_reported", conf=0.1)]))["R09"]
    assert f["score"] == 16


def test_contradiction_withholds_score():
    f = by_id(run({"planned_tasks": 20, "overdue_tasks": 6},
                  [signal("I1", "schedule_delay_reported", assertion="negated")]))["R09"]
    assert f["score"] is None and any("Contradictory" in r for r in f["review_reasons"])


@pytest.mark.parametrize("item", [signal("I1", "schedule_delay_reported", status="REJECTED"),
                                  signal("I1", "schedule_delay_reported", assertion="hypothetical"),
                                  signal("I1", "schedule_delay_reported", assertion="negated"),
                                  signal("I1", "unheard_of_type")])
def test_unsupported_document_indicators_create_no_risk(item):
    assert run(docs=[item])["findings"] == []


def test_documented_number_uses_existing_workbook_rule():
    f = by_id(run(docs=[signal("I1", "requirements_change_count", value=12)]))["R03"]
    assert f["score"] == 20 and f["assessment_status"] == "assessed"


def test_source_selection_for_experiments():
    args = ({"planned_tasks": 20, "overdue_tasks": 6}, [signal("I1", "testing_gap_reported")])
    assert set(by_id(run(*args, sources=("metrics",)))) == {"R09"}
    assert set(by_id(run(*args, sources=("documents",)))) == {"R11"}
    assert set(by_id(run(*args))) == {"R09", "R11"}


def test_empty_input_reports_gaps_and_no_findings():
    res = run()
    assert res["findings"] == [] and len(res["data_gaps"]) == 12


def test_reviewer_scores_are_applied_by_the_engine():
    f = by_id(run(docs=[signal("I1", "testing_gap_reported")]))["R11"]
    g = apply_reviewer_scores(f, 4, 3, "seen in sprint review")
    assert (g["score"], g["level"], g["assessment_basis"]) == (12, "High", "reviewer_override")
    with pytest.raises(ValueError):
        apply_reviewer_scores(f, 6, 1)


def test_rates_need_a_label_universe():
    m = evaluate_matching({"s": ["R1"]}, {"s": ["R2"]}, universe=["R1", "R2", "R3", "R4"])
    assert m["false_positive_rate"] == pytest.approx(1 / 3) and m["false_negative_rate"] == 1.0
    assert m["category_coverage"] == 0.0 and m["true_negatives"] == 2


def test_added_triggers_do_not_claim_many_approved_changes():
    data = {"schema_version": "assessment-input-1.0", "project_id": "p", "assessment_id": "a",
            "project_metrics": {"pending_requirements": {"value": 1}}}
    finding = next(f for f in assess(data)["findings"] if f["risk_id"] == "R03")
    assert "not yet approved" in finding["summary"]
