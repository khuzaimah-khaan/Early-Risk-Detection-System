"""Loads and validates the machine-readable seed data in ``risk_engine/data``.

The knowledge base is read-only at run time.  ``load_kb()`` returns a cached
:class:`KnowledgeBase`; pass ``data_dir`` to load a different (e.g. test) set.
Integrity problems are collected and raised together as :class:`KnowledgeBaseError`.
"""
from __future__ import annotations

import functools
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

DATA_DIR = Path(__file__).resolve().parent / "data"
OPERATORS = {">=", ">", "<=", "<", "==", "outside"}
FACTOR_ROLES = {"primary", "corroborating", "confirming", "trigger"}


class KnowledgeBaseError(ValueError):
    """Raised when the seed data is missing or internally inconsistent."""


def normalize_key(text: Any) -> str:
    """Lower-case and collapse non-alphanumerics, so 'KSLOC', 'ksloc ' and 'Size-KSLOC' compare equal."""
    return re.sub(r"[^a-z0-9]+", "_", str(text).strip().lower()).strip("_")


def _read(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise KnowledgeBaseError(f"Missing seed file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise KnowledgeBaseError(f"Invalid JSON in {path}: {exc}") from exc


class KnowledgeBase:
    def __init__(self, data_dir: Optional[Path] = None, extended: bool = False):
        d = Path(data_dir) if data_dir else DATA_DIR
        self.data_dir = d
        ind_doc = _read(d / "indicators.json")
        risk_doc = _read(d / "risks.json")
        mit_doc = _read(d / "mitigations.json")
        self.taxonomy: Dict[str, Any] = _read(d / "sei_taxonomy.json")
        cross_doc = _read(d / "sei_crosswalk.json")
        self.scoring_config: Dict[str, Any] = _read(d / "scoring_config.json")
        self.rules_version: Optional[str] = None
        if extended:        # document signals + operational metrics (data/operational_rules.json)
            ext = _read(d / "operational_rules.json")
            self.rules_version = ext["rules_version"]
            ind_doc["indicators"] += ext["indicators"]
            risk_doc["risks"] += ext["risks"]
            cross_doc["crosswalk"] += ext["crosswalk"]
            for r in risk_doc["risks"]:
                r["factors"] += ext["added_factors"].get(r["risk_id"], [])
                if r["risk_id"] in ext.get("trigger_events", {}):
                    r["trigger_event"] = ext["trigger_events"][r["risk_id"]]

        self.kb_version: str = risk_doc.get("kb_version", "unknown")
        self.indicator_types: Dict[str, dict] = {i["type"]: i for i in ind_doc["indicators"]}
        self.risks: Dict[str, dict] = {r["risk_id"]: r for r in risk_doc["risks"]}
        self.mitigations: Dict[str, dict] = {m["action_id"]: m for m in mit_doc["actions"]}
        self.crosswalk: Dict[str, dict] = {c["risk_id"]: c for c in cross_doc["crosswalk"]}
        self.dataset_label_aggregation: dict = risk_doc.get("dataset_label_aggregation", {})
        self.impact_scale_note: str = risk_doc.get("impact_scale_note", "")

        self.alias_index: Dict[str, str] = {}
        problems: List[str] = []
        for ind in ind_doc["indicators"]:
            names = [ind["type"], ind["id"], ind.get("dataset_column"), *ind.get("aliases", [])]
            for n in filter(None, names):
                key = normalize_key(n)
                if self.alias_index.get(key, ind["type"]) != ind["type"]:
                    problems.append(f"Indicator alias '{n}' is ambiguous ({self.alias_index[key]} vs {ind['type']})")
                self.alias_index[key] = ind["type"]
        if len(self.indicator_types) != len(ind_doc["indicators"]):
            problems.append("Duplicate indicator 'type' values")
        if len(self.risks) != len(risk_doc["risks"]):
            problems.append("Duplicate risk_id values")
        if len(self.mitigations) != len(mit_doc["actions"]):
            problems.append("Duplicate mitigation action_id values")
        problems += self._validate()
        if problems:
            raise KnowledgeBaseError("Knowledge base integrity errors:\n- " + "\n- ".join(problems))

    # ------------------------------------------------------------------ #
    def resolve_indicator_type(self, name: Any) -> Optional[str]:
        """Map any alias / dataset column name / id to the canonical indicator type (or None)."""
        return self.alias_index.get(normalize_key(name))

    def sei_attribute_index(self) -> Dict[str, dict]:
        """attribute_id -> {class, element, attribute} records from the verified taxonomy."""
        out: Dict[str, dict] = {}
        for c in self.taxonomy["classes"]:
            for e in c["elements"]:
                for a in e["attributes"]:
                    out[a["id"]] = {"class_id": c["id"], "class": c["name"], "element_id": e["id"],
                                    "element": e["name"], "attribute_id": a["id"], "attribute": a["name"]}
        return out

    # ------------------------------------------------------------------ #
    def _validate(self) -> List[str]:
        p: List[str] = []
        attr_index = self.sei_attribute_index()
        for rid, r in self.risks.items():
            factor_ids = set()
            primaries = 0
            for f in r["factors"]:
                if f["factor_id"] in factor_ids:
                    p.append(f"{rid}: duplicate factor_id {f['factor_id']}")
                factor_ids.add(f["factor_id"])
                if f["indicator_type"] not in self.indicator_types:
                    p.append(f"{rid}/{f['factor_id']}: unknown indicator type '{f['indicator_type']}'")
                if f["operator"] not in OPERATORS:
                    p.append(f"{rid}/{f['factor_id']}: unsupported operator '{f['operator']}'")
                if f["role"] not in FACTOR_ROLES:
                    p.append(f"{rid}/{f['factor_id']}: unsupported role '{f['role']}'")
                if f["operator"] == "outside" and not (isinstance(f["threshold"], list) and len(f["threshold"]) == 2):
                    p.append(f"{rid}/{f['factor_id']}: 'outside' needs a [low, high] threshold")
                primaries += f["role"] == "primary"
            if primaries < 1 and not any(f["role"] == "trigger" for f in r["factors"]):
                p.append(f"{rid}: no primary or trigger factor")
            sc = r["scoring"]
            if sc["metric_indicator"] is not None and sc["metric_indicator"] not in self.indicator_types:
                p.append(f"{rid}: scoring metric '{sc['metric_indicator']}' is not an indicator type")
            if sc.get("bands"):
                b = sc["bands"]
                if b[0]["lower"] is not None or b[-1]["upper"] is not None:
                    p.append(f"{rid}: first band lower and last band upper must be open (null)")
                for prev, nxt in zip(b, b[1:]):
                    if prev["upper"] is None or prev["upper"] != nxt["lower"]:
                        p.append(f"{rid}: bands are not contiguous at {prev['label']} -> {nxt['label']}")
                for band in b:
                    if not 0 < band["probability"] <= 1:
                        p.append(f"{rid}: band '{band['label']}' probability outside (0,1]")
                probs = [band["probability"] for band in b]
                if sc["metric_indicator"] != "capability_index" and probs != sorted(probs):
                    p.append(f"{rid}: probabilities should not decrease with the metric")
            for mid in r["mitigation_ids"]:
                m = self.mitigations.get(mid)
                if m is None:
                    p.append(f"{rid}: mitigation '{mid}' does not exist")
                elif m["risk_id"] != rid:
                    p.append(f"{rid}: mitigation '{mid}' belongs to {m['risk_id']}")
        for mid, m in self.mitigations.items():
            if m["risk_id"] not in self.risks:
                p.append(f"{mid}: unknown risk '{m['risk_id']}'")
            else:
                known = {f["factor_id"] for f in self.risks[m["risk_id"]]["factors"]}
                for fid in m.get("linked_factor_ids", []):
                    if fid not in known:
                        p.append(f"{mid}: linked factor '{fid}' not defined on {m['risk_id']}")
        for rid, c in self.crosswalk.items():
            if rid not in self.risks:
                p.append(f"crosswalk: unknown risk '{rid}'")
            if c.get("attribute_id"):
                a = attr_index.get(c["attribute_id"])
                if a is None:
                    p.append(f"crosswalk {rid}: attribute '{c['attribute_id']}' is not in the SEI taxonomy")
                elif a["class_id"] != c.get("class_id") or a["element_id"] != c.get("element_id"):
                    p.append(f"crosswalk {rid}: class/element do not match attribute '{c['attribute_id']}'")
        cfg = self.scoring_config
        edges = cfg["likelihood_from_probability"]["edges"]
        if len(edges) != cfg["scale"]["max"] - 1 or edges != sorted(edges):
            p.append("scoring_config: likelihood edges must be ascending with (max-1) entries")
        ranges = cfg["bands"]["ranges"]
        smax = cfg["scale"]["max"] ** 2
        if ranges[0]["min"] != 1 or ranges[-1]["max"] != smax or any(a["max"] + 1 != b["min"] for a, b in zip(ranges, ranges[1:])):
            p.append(f"scoring_config: band ranges must be contiguous and cover 1..{smax}")
        return p


@functools.lru_cache(maxsize=4)
def _cached(data_dir: Optional[str], extended: bool = False) -> KnowledgeBase:
    return KnowledgeBase(Path(data_dir) if data_dir else None, extended)


def load_kb(data_dir: Optional[Path] = None, extended: bool = False) -> KnowledgeBase:
    """Return the (cached) knowledge base. ``data_dir=None`` uses the packaged seed data."""
    return _cached(str(data_dir) if data_dir else None, extended)
