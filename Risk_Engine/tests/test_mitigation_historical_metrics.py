import numpy as np
import pytest
from risk_engine.evaluation_metrics import (confusion_matrix, evaluate_matching, precision_recall_f1, severity_agreement)
from risk_engine.historical_similarity import SimilarityError, build_reference, compare_project, indicators_to_features
from risk_engine.indicator_matcher import normalize_indicators
from risk_engine.mitigation_retriever import get_mitigations, get_monitoring_indicators
from conftest import ind, needs_dataset


# ---------------------------------------------------------------- mitigation
def test_mitigations_for_sample_risks(kb):
    for rid in ("R01", "R04", "R06"):
        acts = get_mitigations(rid)
        assert [a["kind"] for a in acts] == ["mitigation", "monitoring", "management"]
        assert all(a["action_text"] and a["monitoring_indicator"] for a in acts)
    assert "Negotiate deadline" in get_mitigations("R04", kinds=["mitigation"])[0]["action_text"]


def test_unknown_risk_returns_nothing_no_generation():
    assert get_mitigations("R99") == []


def test_factor_filter_and_no_metadata_passes_filters(kb):
    assert get_mitigations("R05", factor_ids=["F-R05-2"]) == []          # corroborating factor has no linked action
    assert len(get_mitigations("R05", factor_ids=["F-R05-1"], phase="design", methodology="agile")) == 3
    assert get_mitigations("R01", phase="design")[0]["applicability_status"] == "unspecified"


def test_phase_and_methodology_filter_when_metadata_exists(kb, monkeypatch):
    monkeypatch.setitem(kb.mitigations["MIT-R01-MIT"], "applicable_phases", ["Design"])
    monkeypatch.setitem(kb.mitigations["MIT-R01-MON"], "applicable_methodologies", ["Waterfall"])
    ids = lambda **k: [a["action_id"] for a in get_mitigations("R01", kb=kb, **k)]
    assert "MIT-R01-MIT" in ids(phase="design") and "MIT-R01-MIT" not in ids(phase="testing")
    assert "MIT-R01-MON" not in ids(methodology="Scrum") and "MIT-R01-MON" in ids(methodology="waterfall")
    assert "MIT-R01-MIT" in ids()


def test_monitoring_indicators(kb):
    assert get_monitoring_indicators("R04") == ["Recalculate SPI each sprint; trigger at SPI > 1.5-1.8"]


# ---------------------------------------------------------------- similarity
@needs_dataset
def test_similarity_identical_row_ranks_first_with_explanation(df):
    row = df.iloc[41]
    r = compare_project(row.to_dict(), build_reference(df), k=3)
    assert r["neighbours"][0]["project_id"] == int(row.Project_ID) and r["neighbours"][0]["similarity"] == 1.0
    assert r["coverage"] == 1.0 and r["neighbours"][0]["closest_features"] and "NOT a failure probability" in r["notice"]


@needs_dataset
def test_similarity_missing_values_and_labels_hidden(df):
    ref = build_reference(df)
    r = compare_project({"KSLOC": 80, "CPLX": 3, "Team_Size": None, "Defect_Trend": float("nan"), "Capability_Index": 2}, ref)
    assert r["compared_features"] == ["KSLOC", "CPLX", "Capability_Index"] and "Team_Size" in r["skipped_features"]
    assert all("synthetic_label" not in n for n in r["neighbours"])
    r2 = compare_project({"KSLOC": 80, "CPLX": 3, "Capability_Index": 2}, ref, include_synthetic_labels=True)
    assert "synthetic" in r2["neighbours"][0]["label_note"]


@needs_dataset
def test_similarity_errors_and_range_flag(df):
    ref = build_reference(df)
    with pytest.raises(SimilarityError):
        compare_project({"KSLOC": 80, "CPLX": 3}, ref)
    with pytest.raises(SimilarityError):
        compare_project({"KSLOC": 80, "CPLX": 3, "Team_Size": 5}, ref, k=0)
    r = compare_project({"KSLOC": 99999, "CPLX": 3, "Team_Size": 5}, ref)
    assert r["out_of_reference_range"] == ["KSLOC"] and 0 <= r["neighbours"][0]["similarity"] <= 1


def test_indicators_to_features_handles_conflicts():
    norm, _ = normalize_indicators([ind("a", "ksloc", 10), ind("b", "ksloc", 20), ind("c", "team_size", 5)])
    f = indicators_to_features(norm)
    assert f["features"] == {"Team_Size": 5} and f["conflicts"] == ["KSLOC"]


# ---------------------------------------------------------------- metrics
Y = ["a", "a", "b", "b", "c", "c", "c", "a"]
P = ["a", "b", "b", "b", "c", "a", "c", "a"]


def test_metrics_hand_computed():
    cm = confusion_matrix(Y, P)
    assert cm["labels"] == ["a", "b", "c"] and cm["matrix"] == [[2, 1, 0], [0, 2, 0], [1, 0, 2]]
    m = precision_recall_f1(Y, P)
    assert m["per_class"]["a"]["precision"] == pytest.approx(2 / 3) and m["per_class"]["b"]["recall"] == 1.0
    assert m["accuracy"] == pytest.approx(6 / 8) and m["micro"]["f1"] == pytest.approx(6 / 8)


def test_metrics_match_scikit_learn():
    sk = pytest.importorskip("sklearn.metrics")
    rng = np.random.default_rng(0)
    y = rng.choice(["Low", "Medium", "High"], 200).tolist()
    p = rng.choice(["Low", "Medium", "High"], 200).tolist()
    m = precision_recall_f1(y, p, ["Low", "Medium", "High"])
    assert m["macro"]["f1"] == pytest.approx(sk.f1_score(y, p, average="macro"))
    assert m["weighted"]["precision"] == pytest.approx(sk.precision_score(y, p, average="weighted"))
    assert m["micro"]["recall"] == pytest.approx(sk.recall_score(y, p, average="micro"))
    assert confusion_matrix(y, p, ["Low", "Medium", "High"])["matrix"] == sk.confusion_matrix(y, p, labels=["Low", "Medium", "High"]).tolist()
    order = ["Low", "Medium", "High", "Critical"]
    ys, ps = rng.choice(order, 100).tolist(), rng.choice(order, 100).tolist()
    s = severity_agreement(ys, ps)
    idx = {l: i for i, l in enumerate(order)}
    assert s["quadratic_weighted_kappa"] == pytest.approx(sk.cohen_kappa_score([idx[x] for x in ys], [idx[x] for x in ps], weights="quadratic"))
    assert s["linear_weighted_kappa"] == pytest.approx(sk.cohen_kappa_score([idx[x] for x in ys], [idx[x] for x in ps], weights="linear"))


def test_metrics_edge_cases():
    assert precision_recall_f1(["a", "a"], ["b", "b"])["per_class"]["a"]["f1"] == 0.0
    with pytest.raises(ValueError):
        confusion_matrix([], [])
    with pytest.raises(ValueError):
        precision_recall_f1(["a"], ["a", "b"])
    with pytest.raises(ValueError):
        severity_agreement(["Low"], ["Severe"])
    perfect = severity_agreement(["Low", "High"], ["Low", "High"])
    assert perfect["exact_agreement"] == 1.0 and perfect["quadratic_weighted_kappa"] == 1.0
    assert severity_agreement(["Low", "Low"], ["Low", "Low"])["quadratic_weighted_kappa"] is None


def test_evaluate_matching():
    m = evaluate_matching({"s1": ["R01", "R02"], "s2": []}, {"s1": ["R01", "R03"], "s2": []})
    assert (m["true_positives"], m["false_positives"], m["false_negatives"]) == (1, 1, 1) and m["f1"] == 0.5
    assert m["per_scenario"]["s1"] == {"missed": ["R02"], "unexpected": ["R03"]}
    with pytest.raises(ValueError):
        evaluate_matching({"a": []}, {"b": []})
