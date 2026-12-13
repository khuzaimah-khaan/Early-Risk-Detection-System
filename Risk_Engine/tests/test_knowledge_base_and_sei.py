import json, shutil
import pytest
from risk_engine import sei_mapper as sei
from risk_engine.knowledge_base import KnowledgeBase, KnowledgeBaseError, DATA_DIR, load_kb
from conftest import needs_dataset


def test_seed_data_counts_and_ids(kb):
    assert len(kb.risks) == 8 and len(kb.mitigations) == 24 and len(kb.indicator_types) == 13
    assert sorted(kb.risks) == [f"R0{i}" for i in range(1, 9)]


def test_every_risk_has_three_actions_and_pending_review_status(kb):
    for r in kb.risks.values():
        assert len(r["mitigation_ids"]) == 3 and r["review_status"] == "seed_pending_review"


@needs_dataset
def test_mitigation_text_is_verbatim_from_workbook(kb):
    from scripts.generate_seed_data import parse_rmmm  # noqa
    from risk_engine.dataset_io import default_dataset_path
    rmmm = parse_rmmm(default_dataset_path())
    for m in kb.mitigations.values():
        assert m["text"] == rmmm[m["risk_id"]]["actions"][m["kind"]]


def test_alias_resolution(kb):
    for alias in ("KSLOC", "ksloc", "Size-KSLOC", "IND-01"):
        assert kb.resolve_indicator_type(alias) == "ksloc"
    assert kb.resolve_indicator_type("CPLX") == "product_complexity"
    assert kb.resolve_indicator_type("nonsense") is None


def test_taxonomy_shape_matches_verified_sei_structure(kb):
    idx = kb.sei_attribute_index()
    assert len(kb.taxonomy["classes"]) == 3
    assert sum(len(c["elements"]) for c in kb.taxonomy["classes"]) == 13
    assert len(idx) == 64
    assert idx["A.1.a"]["attribute"] == "Stability" and idx["C.1.a"]["attribute"] == "Schedule"


def test_broken_kb_is_rejected(tmp_path):
    shutil.copytree(DATA_DIR, tmp_path / "d")
    p = tmp_path / "d" / "sei_crosswalk.json"
    doc = json.loads(p.read_text())
    doc["crosswalk"][0]["attribute_id"] = "Z.9.z"
    p.write_text(json.dumps(doc))
    with pytest.raises(KnowledgeBaseError, match="not in the SEI taxonomy"):
        KnowledgeBase(tmp_path / "d")


def test_sei_pending_review_for_proposed_mapping():
    r = sei.map_risk("R03")
    assert r["sei_path"] == "Product Engineering > Requirements > Stability"
    assert r["sei_mapping_status"] == sei.PENDING_REVIEW


def test_sei_unmapped_risk_is_unverified_not_invented():
    for rid in ("R06", "R07", "R08", "R99"):
        r = sei.map_risk(rid)
        assert r["sei_mapping_status"] == sei.UNVERIFIED and r["sei_path"] is None and r["sei_class"] is None


def test_sei_reviewed_flag_gives_mapped(tmp_path):
    shutil.copytree(DATA_DIR, tmp_path / "d")
    p = tmp_path / "d" / "sei_crosswalk.json"
    doc = json.loads(p.read_text())
    for c in doc["crosswalk"]:
        if c["risk_id"] == "R04":
            c["reviewed"], c["reviewed_by"] = True, "supervisor"
    p.write_text(json.dumps(doc))
    assert sei.map_risk("R04", KnowledgeBase(tmp_path / "d"))["sei_mapping_status"] == sei.MAPPED


def test_sei_path_validation_and_name_lookup():
    assert sei.is_valid_path("A", "A.1", "A.1.a") and not sei.is_valid_path("B", "A.1", "A.1.a")
    assert sei.lookup_path(" product engineering", "REQUIREMENTS", "stability")["sei_attribute_id"] == "A.1.a"
    assert sei.lookup_path("Product Engineering", "Requirements", "Made Up")["sei_mapping_status"] == sei.UNVERIFIED
