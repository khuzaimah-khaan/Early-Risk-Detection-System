"""Reproducible audit of Software_Project_Risk_DATASET.xlsx (task: dataset audit code).

Run:  python -m risk_engine audit      (writes outputs/dataset_audit/audit_report.{json,md})

Sections: structure & quality, domain validity, derived-field checks, label generation (can the
label be re-computed from features?), leakage experiment, fields excluded from downstream use.
Nothing here is tuned; every number is computed from the workbook on each run.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from .dataset_io import FEATURE_COLUMNS, default_dataset_path, load_calculation_sheet, load_dataset
from .evaluation_metrics import confusion_matrix, precision_recall_f1
from .knowledge_base import load_kb
from .scoring_engine import band_lookup

LABEL_FEATURES = ["KSLOC", "CPLX", "Requirements_Change_Count", "Schedule_Pressure_Index", "Capability_Index", "Defect_Density"]
RISK_COLUMN = {"R01": ("KSLOC", "ProductSize"), "R02": ("CPLX", "Technology"), "R03": ("Requirements_Change_Count", "Customer"),
               "R04": ("Schedule_Pressure_Index", "Process"), "R05": ("Capability_Index", "Staff"), "R06": ("Defect_Density", "Quality")}
CPLX_EAF = {1: 0.73, 2: 0.87, 3: 1.00, 4: 1.17, 5: 1.34}
CAP_EAF = {1: 1.369, 2: 1.0, 3: 0.748}
DOMAIN = {"CPLX": (1, 5), "Capability_Index": (1, 3), "Defect_Trend": (1, 3), "Risk_Level": (1, 3), "Defect_Resolution_Rate": (0, 100),
          "Requirements_Change_Count": (0, None), "Team_Size": (1, None), "KSLOC": (0, None), "Defect_Count": (0, None)}


def structure(df: pd.DataFrame) -> Dict[str, Any]:
    desc = df[FEATURE_COLUMNS].describe().T[["min", "25%", "50%", "75%", "max", "mean", "std"]].round(3)
    return {"rows": int(len(df)), "columns": int(df.shape[1]), "dtypes": {c: str(t) for c, t in df.dtypes.items()},
            "missing_values_total": int(df.isna().sum().sum()), "missing_by_column": {c: int(v) for c, v in df.isna().sum().items() if v},
            "duplicate_rows": int(df.duplicated().sum()), "duplicate_project_ids": int(df.Project_ID.duplicated().sum()),
            "label_counts": df.Risk_Label.value_counts().to_dict(),
            "label_level_consistent": bool((df.Risk_Label == df.Risk_Level.map({1: "Low", 2: "Medium", 3: "High"})).all()),
            "feature_summary": desc.to_dict(orient="index")}


def domain_validity(df: pd.DataFrame) -> Dict[str, Any]:
    bad = {}
    for c, (lo, hi) in DOMAIN.items():
        mask = pd.Series(False, index=df.index)
        if lo is not None:
            mask |= df[c] < lo
        if hi is not None:
            mask |= df[c] > hi
        bad[c] = int(mask.sum())
    non_int = {c: int((df[c] % 1 != 0).sum()) for c in ("CPLX", "Capability_Index", "Defect_Trend", "Requirements_Change_Count", "Team_Size", "Defect_Count")}
    return {"out_of_domain_rows": bad, "non_integer_rows": non_int, "all_valid": not any(bad.values()) and not any(non_int.values())}


def derived_fields(df: pd.DataFrame) -> Dict[str, Any]:
    dens = (df.Defect_Count / df.KSLOC)
    dur = (3.67 * df.Effort_PM ** 0.28 / df.Schedule_Pressure_Index).round(2)
    eaf = df.CPLX.map(CPLX_EAF) * df.Capability_Index.map(CAP_EAF)
    effort = 2.94 * df.KSLOC ** 1.10 * eaf
    rel = ((effort - df.Effort_PM).abs() / df.Effort_PM)
    return {
        "Defect_Density == Defect_Count / KSLOC": {"max_abs_diff": round(float((dens - df.Defect_Density).abs().max()), 4),
                                                  "rows_within_0.01": int(((dens - df.Defect_Density).abs() <= 0.01).sum())},
        "Duration_Months == ROUND(3.67 * Effort_PM^0.28 / SPI, 2)": {"exact_matches": int((dur == df.Duration_Months).sum()),
                                                                     "max_abs_diff": round(float((dur - df.Duration_Months).abs().max()), 4)},
        "Effort_PM ~ 2.94 * KSLOC^1.10 * EAF(CPLX) * EAF(Capability)": {"median_relative_error": round(float(rel.median()), 4),
                                                                          "rows_within_1pct": int((rel <= 0.01).sum()), "rows_within_5pct": int((rel <= 0.05).sum())},
        "interpretation": "Defect_Density (= Defect_Count / KSLOC) and Duration_Months (= 3.67 * Effort_PM^0.28 / SPI) are exact derivations, "
                          "so Effort_PM and Duration_Months together determine Schedule_Pressure_Index, which is label-defining. "
                          "Effort_PM only roughly follows the COCOMO II formula with the assumed EAF multipliers (see error above); "
                          "it is not an exact derivation.",
    }


def label_reproduction(df: pd.DataFrame, calc: pd.DataFrame) -> Dict[str, Any]:
    """Recompute Risk_Label from the six label-defining features with the engine's own band rules."""
    kb = load_kb()
    w = kb.dataset_label_aggregation["weights"]
    cat = {rid: kb.risks[rid]["category_code"] for rid in RISK_COLUMN}
    p_ok = {}
    score = np.zeros(len(df))
    mismatches = {}
    merged = df[["Project_ID"]].merge(calc, on="Project_ID", how="left")
    for rid, (col, sheet_name) in RISK_COLUMN.items():
        risk = kb.risks[rid]
        bands = [band_lookup(risk, v) for v in df[col]]
        P = np.array([b["probability"] for b in bands])
        I = np.array([b["impact"] for b in bands])
        mismatches[rid] = {"probability_mismatch_vs_workbook": int((~np.isclose(P, merged[f"Prob_{sheet_name}"])).sum()),
                           "impact_mismatch_vs_workbook": int((I != merged[f"Impact_{sheet_name}"]).sum())}
        score += w[cat[rid]] * P * I
    lo, hi = np.percentile(score, [100 / 3, 200 / 3])
    label = np.where(score <= lo, "Low", np.where(score <= hi, "Medium", "High"))
    return {"label_defining_features": LABEL_FEATURES, "category_weights": w, "percentile_thresholds": [round(float(lo), 4), round(float(hi), 4)],
            "per_category_check_vs_workbook_sheet": mismatches,
            "overall_score_max_abs_diff_vs_workbook": round(float(np.abs(score - merged["Overall_Project_Risk_Score"]).max()), 8),
            "labels_reproduced": int((label == df.Risk_Label.values).sum()), "labels_total": int(len(df)),
            "label_reproduction_rate": round(float((label == df.Risk_Label.values).mean()), 6),
            "conclusion": "Risk_Label is a deterministic, percentile-thresholded function of six feature columns. "
                          "It is a synthetic rule-derived target, not an observed project outcome."}


def leakage_experiment(df: pd.DataFrame, seed: int = 42) -> Dict[str, Any]:
    try:
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import train_test_split
        from sklearn.preprocessing import StandardScaler
        from sklearn.tree import DecisionTreeClassifier
    except ImportError:
        return {"skipped": "scikit-learn is not installed (pip install scikit-learn)"}
    sets = {
        "A_all_12_features (as in ML_Model notebook)": FEATURE_COLUMNS,
        "B_six_label_defining_features": LABEL_FEATURES,
        "C_other_six_features (Effort, Duration, Team_Size, Defect_Count, Resolution_Rate, Trend)":
            ["Effort_PM", "Duration_Months", "Team_Size", "Defect_Count", "Defect_Resolution_Rate", "Defect_Trend"],
        "D_independent_features_only (Team_Size, Resolution_Rate, Trend)": ["Team_Size", "Defect_Resolution_Rate", "Defect_Trend"],
    }
    y = df.Risk_Label
    out = {"protocol": f"stratified 80/20 split, random_state={seed}; DecisionTree(random_state={seed}) and scaled LogisticRegression; "
                       "metrics from risk_engine.evaluation_metrics", "results": {}}
    for name, cols in sets.items():
        Xtr, Xte, ytr, yte = train_test_split(df[cols], y, test_size=0.2, random_state=seed, stratify=y)
        sc = StandardScaler().fit(Xtr)
        for mname, model, tr, te in (("DecisionTree", DecisionTreeClassifier(random_state=seed), Xtr, Xte),
                                     ("LogisticRegression", LogisticRegression(max_iter=2000, random_state=seed), sc.transform(Xtr), sc.transform(Xte))):
            pred = model.fit(tr, ytr).predict(te)
            m = precision_recall_f1(list(yte), list(pred), labels=["Low", "Medium", "High"])
            out["results"].setdefault(name, {})[mname] = {"accuracy": round(m["accuracy"], 4), "macro_f1": round(m["macro"]["f1"], 4),
                                                          "confusion_matrix": confusion_matrix(list(yte), list(pred), ["Low", "Medium", "High"])["matrix"]}
    def rng(prefix):
        accs = [v["accuracy"] for k, m in out["results"].items() if k.startswith(prefix) for v in m.values()]
        return f"{min(accs):.2f}-{max(accs):.2f}"
    out["reading_guide"] = (
        f"Chance level for 3 balanced classes is about 0.33. Sets A and B contain the columns the label is computed from and reach {rng('A')} / {rng('B')} "
        "accuracy; the label is a percentile cut of a banded, weighted score, so simple models approximate it but do not reproduce it exactly "
        "(the rule itself reproduces 100%, see section 3). "
        f"Set C excludes those columns yet reaches {rng('C')}, well above chance, because Effort_PM and Duration_Months jointly determine "
        f"Schedule_Pressure_Index, which is label-defining. Set D, free of these channels, scores {rng('D')}. "
        "Any baseline must be reported as a synthetic-label experiment with leakage caveats, never as real-world failure prediction.")
    return out


def exclusions() -> Dict[str, Any]:
    return {
        "Project_ID": "identifier only; no predictive value",
        "Risk_Level / Risk_Label": "synthetic rule-derived target; excluded from similarity features and never used as ground truth",
        "Effort_PM, Duration_Months, Defect_Count": "derived from other columns; excluded from the default similarity feature set",
        "Risk_Calculation_Engine columns (Prob_/Impact_/RE_/Overall)": "label-generation intermediates; used only to verify the rule implementation",
        "Not in dataset": "no observed outcomes (cost/schedule overrun, failure) exist, so no real failure probability can be derived",
    }


def run_audit(dataset: Optional[str] = None, out_dir: Optional[str] = None) -> Dict[str, Any]:
    path = Path(dataset) if dataset else default_dataset_path()
    df, calc = load_dataset(path), load_calculation_sheet(path)
    report = {"generated_on": date.today().isoformat(), "dataset": path.name, "structure": structure(df), "domain_validity": domain_validity(df),
              "derived_fields": derived_fields(df), "label_generation": label_reproduction(df, calc),
              "leakage_experiment": leakage_experiment(df), "excluded_or_restricted_fields": exclusions(),
              "provenance_note": "The workbook's methodology sheet describes the data as simulated scenarios built to match COCOMO81/NASA ranges."}
    out = Path(out_dir) if out_dir else Path(__file__).resolve().parents[1] / "outputs" / "dataset_audit"
    out.mkdir(parents=True, exist_ok=True)
    (out / "audit_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (out / "audit_report.md").write_text(to_markdown(report), encoding="utf-8")
    print(f"Audit written to {out}")
    return report


def to_markdown(r: Dict[str, Any]) -> str:
    s, d, df_, lg, lk = r["structure"], r["domain_validity"], r["derived_fields"], r["label_generation"], r["leakage_experiment"]
    L = [f"# Dataset audit - {r['dataset']}", f"Generated {r['generated_on']} by `python -m risk_engine audit`.", "",
         "## 1. Structure and quality",
         f"- {s['rows']} rows x {s['columns']} columns; missing values: {s['missing_values_total']}; duplicate rows: {s['duplicate_rows']}; duplicate IDs: {s['duplicate_project_ids']}",
         f"- Label counts: {s['label_counts']} (Risk_Level and Risk_Label consistent: {s['label_level_consistent']})",
         f"- Domain validity (ranges / integer-ness): {'all valid' if d['all_valid'] else d}", "",
         "## 2. Derived fields"]
    for k, v in df_.items():
        L.append(f"- **{k}**: {v}" if k != "interpretation" else f"- {v}")
    L += ["", "## 3. Label generation",
          f"- Label-defining features: {', '.join(lg['label_defining_features'])}",
          f"- Labels re-computed from features with the engine's band rules: **{lg['labels_reproduced']}/{lg['labels_total']}** ({lg['label_reproduction_rate']:.2%})",
          f"- Max |score difference| vs workbook: {lg['overall_score_max_abs_diff_vs_workbook']}; percentile thresholds: {lg['percentile_thresholds']}",
          f"- Per-category probability/impact mismatches vs workbook columns: {lg['per_category_check_vs_workbook_sheet']}",
          f"- {lg['conclusion']}", "", "## 4. Leakage experiment"]
    if "skipped" in lk:
        L.append(f"- {lk['skipped']}")
    else:
        L += [f"- Protocol: {lk['protocol']}", "", "| Feature set | Model | Accuracy | Macro F1 |", "|---|---|---|---|"]
        for name, models in lk["results"].items():
            for m, v in models.items():
                L.append(f"| {name} | {m} | {v['accuracy']} | {v['macro_f1']} |")
        L += ["", lk["reading_guide"]]
    L += ["", "## 5. Excluded / restricted fields"] + [f"- **{k}**: {v}" for k, v in r["excluded_or_restricted_fields"].items()]
    L += ["", f"> {r['provenance_note']}", ""]
    return "\n".join(L)
