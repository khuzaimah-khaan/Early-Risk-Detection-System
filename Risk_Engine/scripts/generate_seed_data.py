"""Generate the machine-readable seed data in risk_engine/data/ from the project workbook.

Why a script?  The RMMM (mitigation / monitoring / management) text and the
probability / impact band rules are taken *verbatim* from
``Dataset/Software_Project_Risk_DATASET.xlsx`` so nothing is retyped by hand.
Hand-authored parts (risk_event, potential_impacts, evidence requirements,
SEI crosswalk proposals) are written below, kept close to the workbook wording,
and every record is marked ``review_status = seed_pending_review``.

Run from the Risk_Engine folder:
    python scripts/generate_seed_data.py [path/to/Software_Project_Risk_DATASET.xlsx]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "risk_engine" / "data"
DEFAULT_WORKBOOK = ROOT.parent / "Dataset" / "Software_Project_Risk_DATASET.xlsx"
WORKBOOK_NAME = "Software_Project_Risk_DATASET.xlsx"
KB_VERSION = "kb-0.1.0"

# --------------------------------------------------------------------------- #
# Indicator vocabulary (the 12 measurable columns of the Dataset sheet)
# --------------------------------------------------------------------------- #
INDICATORS = [
    # id, type, dataset column, name, kind, unit, (min, max), aliases
    ("IND-01", "ksloc", "KSLOC", "Estimated software size", "numeric", "KSLOC", (0, None),
     ["size_ksloc", "kloc", "estimated_size_ksloc", "software_size"]),
    ("IND-02", "product_complexity", "CPLX", "Product complexity (COCOMO II CPLX, 1=VL..5=VH)", "integer", "ordinal 1-5", (1, 5),
     ["cplx", "complexity", "complexity_rating"]),
    ("IND-03", "effort_pm", "Effort_PM", "Estimated development effort", "numeric", "person-months", (0, None),
     ["effort", "effort_person_months"]),
    ("IND-04", "duration_months", "Duration_Months", "Allocated calendar duration", "numeric", "months", (0, None),
     ["duration", "schedule_months"]),
    ("IND-05", "capability_index", "Capability_Index", "Team capability (ACAP/PCAP composite, 1=Low..3=High)", "integer", "ordinal 1-3", (1, 3),
     ["team_capability", "capability"]),
    ("IND-06", "requirements_change_count", "Requirements_Change_Count", "Approved requirement change requests", "integer", "count", (0, None),
     ["requirement_changes", "change_requests", "approved_change_requests", "req_change_count"]),
    ("IND-07", "schedule_pressure_index", "Schedule_Pressure_Index", "Schedule pressure index (COCOMO II TDEV / allocated duration)", "numeric", "ratio", (0, None),
     ["spi", "schedule_pressure"]),
    ("IND-08", "team_size", "Team_Size", "Number of developers", "integer", "headcount", (1, None),
     ["developers", "headcount"]),
    ("IND-09", "defect_count", "Defect_Count", "Total defects detected", "integer", "count", (0, None),
     ["defects", "total_defects"]),
    ("IND-10", "defect_density", "Defect_Density", "Defects per KLOC", "numeric", "defects/KLOC", (0, None),
     ["defects_per_kloc", "defect_density_per_kloc"]),
    ("IND-11", "defect_resolution_rate", "Defect_Resolution_Rate", "Defect resolution rate", "numeric", "percent 0-100", (0, 100),
     ["resolution_rate", "drr"]),
    ("IND-12", "defect_trend", "Defect_Trend", "Defect trend (1=Decreasing, 2=Stable, 3=Increasing)", "integer", "ordinal 1-3", (1, 3),
     ["trend"]),
    # Not a dataset column: needed to verify the '2+ consecutive periods' wording of RMMM risk R08.
    ("IND-13", "defect_increase_consecutive_periods", None, "Consecutive periods with a >=10% defect-count rise", "integer", "count of periods", (0, None),
     ["consecutive_defect_increases"]),
]

# --------------------------------------------------------------------------- #
# Hand-authored risk content. Bands are copied from the workbook IF() formulas
# (strict '<' upper bounds) and are cross-checked against all 1,500 dataset rows
# in tests/test_scoring_engine.py.
# --------------------------------------------------------------------------- #
def _bands(rows):
    return [{"lower": lo, "upper": up, "probability": p, "impact": i, "label": lab} for lo, up, p, i, lab in rows]

RISKS = {
    "R01": dict(
        title="Very large system size", category_code="PS", category="Product Size",
        risk_event="Integration defects and estimation error grow beyond plan because the system is very large.",
        potential_impacts=["Increased integration defects", "Schedule and cost overrun if the size estimate is exceeded"],
        factors=[dict(factor_id="F-R01-1", label="Estimated size is 120 KSLOC or more", indicator_type="ksloc",
                      operator=">=", threshold=120, role="primary")],
        metric="ksloc", rmmm_impact=4,
        bands=_bands([(None, 25, 0.30, 1, "< 25 KSLOC"), (25, 75, 0.50, 2, "25 to < 75 KSLOC"),
                      (75, 120, 0.65, 3, "75 to < 120 KSLOC"), (120, None, 0.80, 4, ">= 120 KSLOC")]),
        evidence_requirement="A document statement or estimate giving the system size (KSLOC or an equivalent size measure converted to KSLOC).",
        rule_sheet_row="Product Size Risk"),
    "R02": dict(
        title="High product complexity", category_code="TE", category="Technology",
        risk_event="Defect injection and implementation difficulty rise because product complexity is rated High or Very High.",
        potential_impacts=["Higher defect-injection rate", "Greater implementation difficulty"],
        factors=[dict(factor_id="F-R02-1", label="Product complexity (CPLX) is High or Very High", indicator_type="product_complexity",
                      operator=">=", threshold=4, role="primary")],
        metric="product_complexity", rmmm_impact=3,
        bands=_bands([(None, 2, 0.30, 1, "CPLX 1 (Very Low)"), (2, 3, 0.40, 1, "CPLX 2 (Low)"), (3, 4, 0.50, 2, "CPLX 3 (Nominal)"),
                      (4, 5, 0.65, 3, "CPLX 4 (High)"), (5, None, 0.80, 4, "CPLX 5 (Very High)")]),
        evidence_requirement="A document statement from which a COCOMO II product-complexity rating (1-5) can be read.",
        rule_sheet_row="Technology Risk"),
    "R03": dict(
        title="Requirements volatility", category_code="CU", category="Customer",
        risk_event="Scope creep and re-estimation occur because many requirement changes have been approved.",
        potential_impacts=["Scope creep", "Re-estimation and re-design"],
        factors=[dict(factor_id="F-R03-1", label="10 or more approved requirement change requests", indicator_type="requirements_change_count",
                      operator=">=", threshold=10, role="primary")],
        metric="requirements_change_count", rmmm_impact=4,
        bands=_bands([(None, 4, 0.25, 1, "0-3 change requests"), (4, 7, 0.45, 2, "4-6 change requests"),
                      (7, 10, 0.65, 3, "7-9 change requests"), (10, None, 0.85, 4, ">= 10 change requests")]),
        evidence_requirement="A change log, change-control record or statement giving the number of approved requirement change requests.",
        rule_sheet_row="Customer Risk"),
    "R04": dict(
        title="Severe schedule compression", category_code="PR", category="Process",
        risk_event="Delivery is threatened because the allocated duration is far shorter than the COCOMO II estimate.",
        potential_impacts=["Threat to successful delivery"],
        factors=[dict(factor_id="F-R04-1", label="Schedule pressure index is 1.8 or more", indicator_type="schedule_pressure_index",
                      operator=">=", threshold=1.8, role="primary")],
        metric="schedule_pressure_index", rmmm_impact=4,
        bands=_bands([(None, 1.0, 0.20, 1, "SPI < 1.0"), (1.0, 1.3, 0.45, 2, "SPI 1.0 to < 1.3"),
                      (1.3, 1.8, 0.70, 3, "SPI 1.3 to < 1.8"), (1.8, None, 0.90, 4, "SPI >= 1.8")]),
        evidence_requirement="A schedule-pressure ratio, or the data needed to state it (estimated effort and allocated duration).",
        rule_sheet_row="Process Risk"),
    "R05": dict(
        title="Low team capability", category_code="ST", category="Staff",
        risk_event="Defect injection and rework rise because analyst/programmer capability is Low.",
        potential_impacts=["Higher defect injection", "More rework"],
        factors=[
            dict(factor_id="F-R05-1", label="Team capability is Low", indicator_type="capability_index",
                 operator="==", threshold=1, role="primary"),
            dict(factor_id="F-R05-2", label="Team size is outside the 5-9 range", indicator_type="team_size",
                 operator="outside", threshold=[5, 9], role="corroborating",
                 source="Column_Dictionary: Team_Size (Brooks 1995, optimal 5-9)"),
        ],
        metric="capability_index", rmmm_impact=3,
        bands=_bands([(None, 2, 0.75, 3, "Capability Low"), (2, 3, 0.45, 2, "Capability Medium"), (3, None, 0.20, 1, "Capability High")]),
        evidence_requirement="A document statement from which the team's analyst/programmer capability level (Low/Medium/High) can be read.",
        rule_sheet_row="Staff Risk"),
    "R06": dict(
        title="Defect density out of control", category_code="QL", category="Quality",
        risk_event="Product quality is not under control because the defect density is very high.",
        potential_impacts=["Product quality crisis"],
        factors=[dict(factor_id="F-R06-1", label="Defect density is 18 defects/KLOC or more", indicator_type="defect_density",
                      operator=">=", threshold=18, role="primary")],
        metric="defect_density", rmmm_impact=4,
        bands=_bands([(None, 5, 0.20, 1, "< 5 defects/KLOC"), (5, 10, 0.45, 2, "5 to < 10 defects/KLOC"),
                      (10, 18, 0.70, 3, "10 to < 18 defects/KLOC"), (18, None, 0.90, 4, ">= 18 defects/KLOC")]),
        evidence_requirement="Defect-tracker totals, or a stated defect density, together with the system size.",
        rule_sheet_row="Quality Risk"),
    "R07": dict(
        title="Defect backlog accumulating", category_code="PR", category="Process",
        risk_event="A defect backlog accumulates because the defect resolution rate is low.",
        potential_impacts=["Quality-backlog accumulation", "Process-breakdown signal"],
        factors=[dict(factor_id="F-R07-1", label="Defect resolution rate is below 40%", indicator_type="defect_resolution_rate",
                      operator="<", threshold=40, role="primary")],
        metric="defect_resolution_rate", rmmm_impact=3, bands=None,
        evidence_requirement="Resolved and total defect counts (or a stated resolution rate) at a project milestone.",
        rule_sheet_row=None),
    "R08": dict(
        title="Increasing defect trend", category_code="PR", category="Process",
        risk_event="Quality is not under control because the defect count keeps rising from one period to the next.",
        potential_impacts=["Escalating defect counts", "Process-breakdown signal"],
        factors=[
            dict(factor_id="F-R08-1", label="Defect trend is Increasing", indicator_type="defect_trend",
                 operator="==", threshold=3, role="primary"),
            dict(factor_id="F-R08-2", label="Defect count rose in 2 or more consecutive periods",
                 indicator_type="defect_increase_consecutive_periods", operator=">=", threshold=2, role="confirming"),
        ],
        metric="defect_trend", rmmm_impact=3, bands=None,
        evidence_requirement="Defect counts for at least two consecutive reporting periods.",
        rule_sheet_row=None),
}

# SEI crosswalk *proposals* (analyst judgement, NOT yet reviewed). Only risks with a
# reasonably direct attribute are proposed; the rest are deliberately left unmapped.
SEI_PROPOSALS = {
    "R01": ("A", "A.1", "A.1.g", "Requirements > Scale: attribute concerns requirements implying a larger system than the organisation has handled."),
    "R02": ("A", "A.2", "A.2.b", "Design > Difficulty: attribute concerns difficulty of the design/implementation."),
    "R03": ("A", "A.1", "A.1.a", "Requirements > Stability: attribute concerns how much and how often requirements change."),
    "R04": ("C", "C.1", "C.1.a", "Resources > Schedule: attribute concerns adequacy and stability of the schedule."),
    "R05": ("C", "C.1", "C.1.b", "Resources > Staff: attribute concerns staffing level and skills."),
}


def parse_rmmm(workbook: Path) -> dict:
    raw = pd.read_excel(workbook, sheet_name="Risk_Table_RMMM", header=None)
    hdr = raw.index[raw.iloc[:, 0].astype(str).str.strip() == "Risk ID"][0]
    out = {}
    for _, r in raw.iloc[hdr + 1:].iterrows():
        rid = str(r.iloc[0]).strip()
        if not re.fullmatch(r"R\d\d", rid):
            continue
        text = str(r.iloc[5]).strip()
        parts = {}
        for kind in ("MITIGATION", "MONITORING", "MANAGEMENT"):
            m = re.search(rf"{kind}:\s*(.*?)(?=\s+(?:MITIGATION|MONITORING|MANAGEMENT):|$)", text, re.S)
            if not m:
                raise ValueError(f"{rid}: missing {kind} in RMMM text")
            parts[kind.lower()] = m.group(1).strip()
        out[rid] = dict(description=str(r.iloc[1]).strip(), pressman_category=str(r.iloc[2]).strip(),
                        trigger=str(r.iloc[3]).strip().replace("\n", " "), impact=int(r.iloc[4]), actions=parts)
    return out


def sei_taxonomy() -> dict:
    """SEI Software Development Risk Taxonomy (Carr et al., CMU/SEI-93-TR-006).

    Structure verified against SEI-authored material that reproduces the taxonomy
    (B. Gallagher, 'A Taxonomy of Operational Risks', NDIA 2005, 'Development
    Taxonomy' slide). The primary 1993 report PDF could not be fetched
    programmatically (robots.txt), so verification is recorded as secondary-source.
    """
    spec = {
        ("A", "Product Engineering"): {
            ("A.1", "Requirements"): ["Stability", "Completeness", "Clarity", "Validity", "Feasibility", "Precedent", "Scale"],
            ("A.2", "Design"): ["Functionality", "Difficulty", "Interfaces", "Performance", "Testability", "Hardware Constraints", "Non-Developmental Software"],
            ("A.3", "Code and Unit Test"): ["Feasibility", "Testing", "Coding/Implementation"],
            ("A.4", "Integration and Test"): ["Environment", "Product", "System"],
            ("A.5", "Engineering Specialties"): ["Maintainability", "Reliability", "Safety", "Security", "Human Factors", "Specifications"],
        },
        ("B", "Development Environment"): {
            ("B.1", "Development Process"): ["Formality", "Suitability", "Process Control", "Familiarity", "Product Control"],
            ("B.2", "Development System"): ["Capacity", "Suitability", "Usability", "Familiarity", "Reliability", "System Support", "Deliverability"],
            ("B.3", "Management Process"): ["Planning", "Project Organization", "Management Experience", "Program Interfaces"],
            ("B.4", "Management Methods"): ["Monitoring", "Personnel Management", "Quality Assurance", "Configuration Management"],
            ("B.5", "Work Environment"): ["Quality Attitude", "Cooperation", "Communication", "Morale"],
        },
        ("C", "Program Constraints"): {
            ("C.1", "Resources"): ["Schedule", "Staff", "Budget", "Facilities"],
            ("C.2", "Contract"): ["Type of Contract", "Restrictions", "Dependencies"],
            ("C.3", "Program Interfaces"): ["Customer", "Associate Contractors", "Subcontractors", "Prime Contractor", "Corporate Management", "Vendors", "Politics"],
        },
    }
    classes = []
    for (cid, cname), elements in spec.items():
        els = []
        for (eid, ename), attrs in elements.items():
            els.append({"id": eid, "name": ename,
                        "attributes": [{"id": f"{eid}.{chr(97 + i)}", "name": a} for i, a in enumerate(attrs)]})
        classes.append({"id": cid, "name": cname, "elements": els})
    return {
        "taxonomy": "SEI Software Development Risk Taxonomy",
        "reference": "Carr, Konda, Monarch, Ulrich, Walker. Taxonomy-Based Risk Identification. CMU/SEI-93-TR-006, 1993.",
        "verification_status": "verified_secondary_sei_source",
        "verified_against": "B. Gallagher, 'A Taxonomy of Operational Risks', NDIA 2005 (SEI/CMU), Development Taxonomy slide: https://ndia.dtic.mil/wp-content/uploads/2005/systems/tuesday/gallagher.pdf",
        "verification_note": "Primary report PDF (sei.cmu.edu) blocks automated access; re-verify against the primary report before the final thesis.",
        "classes": classes,
    }


def main(workbook: Path) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    rmmm = parse_rmmm(workbook)
    assert sorted(rmmm) == sorted(RISKS), f"RMMM ids {sorted(rmmm)} != authored risks {sorted(RISKS)}"

    # ---- indicators.json
    inds = []
    for iid, typ, col, name, kind, unit, (lo, hi), aliases in INDICATORS:
        inds.append(dict(id=iid, type=typ, dataset_column=col, name=name, value_kind=kind, unit=unit,
                         valid_min=lo, valid_max=hi, aliases=aliases,
                         source="Column_Dictionary" if col else "Risk_Table_RMMM R08 wording"))
    (DATA / "indicators.json").write_text(json.dumps({"schema_version": "1.0", "kb_version": KB_VERSION, "indicators": inds}, indent=2), encoding="utf-8")

    # ---- mitigations.json + risks.json
    mitigations, risks = [], []
    for rid, spec in RISKS.items():
        rm = rmmm[rid]
        factor_ids = [f["factor_id"] for f in spec["factors"] if f["role"] == "primary"]
        mids = []
        for kind in ("mitigation", "monitoring", "management"):
            aid = f"MIT-{rid}-{kind[:3].upper()}"
            mids.append(aid)
            mitigations.append(dict(
                action_id=aid, risk_id=rid, kind=kind, text=rm["actions"][kind],
                monitoring_indicator=rm["trigger"], linked_factor_ids=factor_ids,
                applicable_phases=None, applicable_methodologies=None,
                applicability_note="Phase/methodology applicability is not specified in the source workbook.",
                source=dict(document=WORKBOOK_NAME, sheet="Risk_Table_RMMM", row=rid),
                review_status="seed_pending_review"))
        scoring = dict(metric_indicator=spec["metric"], rmmm_impact=spec["rmmm_impact"], bands=spec["bands"],
                       likelihood_basis="band_table" if spec["bands"] else "none_defined",
                       note=None if spec["bands"] else "The workbook defines an impact for this risk (Risk_Table_RMMM) but no probability rule, so likelihood must be supplied by a reviewer.")
        risks.append(dict(
            risk_id=rid, title=spec["title"], category_code=spec["category_code"], category=spec["category"],
            pressman_category=rm["pressman_category"], description=rm["description"],
            risk_event=spec["risk_event"], potential_impacts=spec["potential_impacts"],
            factors=spec["factors"], scoring=scoring,
            evidence_requirement=spec["evidence_requirement"], mitigation_ids=mids,
            sources=[f"{WORKBOOK_NAME} > Risk_Table_RMMM > {rid}"] + ([f"{WORKBOOK_NAME} > Risk_Assessment_Rules > {spec['rule_sheet_row']}"] if spec["rule_sheet_row"] else []),
            review_status="seed_pending_review"))

    # category weights (Risk_Calculation_Engine!Y6:Y11) - used only by the dataset audit
    weights = {"PS": 0.18, "TE": 0.14, "CU": 0.20, "PR": 0.24, "ST": 0.10, "QL": 0.14}
    (DATA / "risks.json").write_text(json.dumps(dict(
        schema_version="1.0", kb_version=KB_VERSION, source_workbook=WORKBOOK_NAME,
        impact_scale_note="Workbook impact scale is ASCENDING: 1=Negligible, 2=Marginal, 3=Critical, 4=Catastrophic (disclosed inversion of Pressman's descending scale).",
        dataset_label_aggregation=dict(weights=weights, source="Risk_Calculation_Engine!X6:Y11", note="Proposed by the dataset authors, not a Pressman formula. Used only to audit/reproduce the dataset labels."),
        risks=risks), indent=2), encoding="utf-8")
    (DATA / "mitigations.json").write_text(json.dumps(dict(schema_version="1.0", kb_version=KB_VERSION, actions=mitigations), indent=2), encoding="utf-8")

    # ---- SEI taxonomy + crosswalk
    tax = sei_taxonomy()
    (DATA / "sei_taxonomy.json").write_text(json.dumps(tax, indent=2), encoding="utf-8")
    cross = []
    for rid in RISKS:
        if rid in SEI_PROPOSALS:
            c, e, a, note = SEI_PROPOSALS[rid]
            cross.append(dict(risk_id=rid, class_id=c, element_id=e, attribute_id=a, reviewed=False, reviewed_by=None, mapping_note=note))
        else:
            cross.append(dict(risk_id=rid, class_id=None, element_id=None, attribute_id=None, reviewed=False, reviewed_by=None,
                              mapping_note="No SEI mapping proposed; requires manual review."))
    (DATA / "sei_crosswalk.json").write_text(json.dumps(dict(
        schema_version="1.0", kb_version=KB_VERSION,
        note="Proposals are analyst judgement. Set reviewed=true (and reviewed_by) only after a team/supervisor check; until then the mapper reports 'mapped_pending_review'.",
        crosswalk=cross), indent=2), encoding="utf-8")

    # ---- scoring_config.json
    (DATA / "scoring_config.json").write_text(json.dumps(dict(
        scoring_rule_version="sr-0.1.0-proposed",
        scale=dict(min=1, max=5),
        likelihood_from_probability=dict(
            method="equal_width_bins", edges=[0.2, 0.4, 0.6, 0.8],
            note="PROPOSED conversion of the workbook's band probabilities (0.20-0.90) to a 1-5 likelihood: p<=0.2->1, <=0.4->2, <=0.6->3, <=0.8->4, >0.8->5. Not approved."),
        impact_map={"1": 1, "2": 2, "3": 3, "4": 4},
        impact_map_note="Workbook impact levels 1-4 are used as-is on the 1-5 scale (level 5 is not produced by any source rule).",
        bands=dict(
            approved=False, approved_by=None, approved_on=None,
            note="Bands proposed in the team work plan; they require supervisor/team approval before being treated as final.",
            ranges=[dict(label="Low", min=1, max=4), dict(label="Medium", min=5, max=9),
                    dict(label="High", min=10, max=15), dict(label="Critical", min=16, max=25)]),
        allow_provisional_levels=True,
        evidence=dict(min_extraction_confidence=0.5, require_evidence_reference=True,
                      note="Default confidence gate is a placeholder to be agreed with Tayyaba; confidence only gates review and never enters the score.")),
        indent=2), encoding="utf-8")
    print(f"Seed data written to {DATA} ({len(risks)} risks, {len(mitigations)} actions, {len(inds)} indicator types)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_WORKBOOK)
