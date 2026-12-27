"""Descriptive similarity to historical projects (task: historical_similarity.py).

This module answers: *"Which projects in the reference dataset look most like this one, and why?"*
It is purely descriptive:

* it never produces a failure probability or a predicted risk label;
* the dataset's Risk_Label is a rule-derived synthetic target, so labels are excluded from the output
  unless ``include_synthetic_labels=True`` (and are then clearly marked synthetic);
* only features present in BOTH the query and the reference are compared; missing values are skipped
  and the coverage is reported.

Method: range-normalised absolute difference per feature (Gower-style), similarity = 1 - mean
difference over the compared features.  Query values outside the reference range are clipped to the
range for the distance and flagged.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence

import numpy as np
import pandas as pd

from .dataset_io import load_dataset

# Non-redundant default features.  Excluded because the dataset audit shows they are derived from others:
#   Effort_PM (from KSLOC, CPLX, Capability), Duration_Months (from Effort and SPI), Defect_Count (= density x KSLOC).
DEFAULT_FEATURES = ["KSLOC", "CPLX", "Capability_Index", "Requirements_Change_Count", "Schedule_Pressure_Index",
                    "Team_Size", "Defect_Density", "Defect_Resolution_Rate", "Defect_Trend"]
NOTICE = ("Descriptive similarity to rows of a rule-derived, synthetic-scenario dataset. It is NOT a failure probability "
          "and NOT a prediction of this project's risk level.")


class SimilarityError(ValueError):
    pass


def build_reference(df: Optional[pd.DataFrame] = None, features: Sequence[str] = DEFAULT_FEATURES) -> Dict[str, Any]:
    """Per-feature min/max (for normalisation) plus the frame itself."""
    df = load_dataset() if df is None else df
    feats = [f for f in features if f in df.columns]
    if not feats:
        raise SimilarityError("None of the requested features exist in the reference data.")
    before = len(df)
    df = df.drop_duplicates(subset=feats)                     # identical feature rows would be repeated as neighbours
    return {"df": df, "features": feats, "min": df[feats].min(), "max": df[feats].max(), "duplicates_removed": before - len(df)}


def _clean(project: Dict[str, Any], feats: Sequence[str]) -> Dict[str, float]:
    out = {}
    for f in feats:
        v = project.get(f)
        if v is None or isinstance(v, bool):
            continue
        try:
            x = float(v)
        except (TypeError, ValueError):
            continue
        if np.isfinite(x):
            out[f] = x
    return out


def compare_project(project: Dict[str, Any], reference: Optional[Dict[str, Any]] = None, *, k: int = 5,
                    features: Optional[Sequence[str]] = None, min_features: int = 3,
                    include_synthetic_labels: bool = False) -> Dict[str, Any]:
    """Find the ``k`` most similar reference projects and explain the similarity.

    ``project`` is keyed by *dataset column names* (e.g. ``{"KSLOC": 80, "CPLX": 3}``).
    Raises :class:`SimilarityError` if fewer than ``min_features`` features are comparable.
    """
    if k < 1:
        raise SimilarityError("k must be >= 1")
    ref = reference or build_reference(features=features or DEFAULT_FEATURES)
    feats = [f for f in (features or ref["features"]) if f in ref["features"]]
    q = _clean(project, feats)
    used = [f for f in feats if f in q]
    if len(used) < min_features:
        raise SimilarityError(f"Only {len(used)} comparable feature(s) {used}; at least {min_features} are required.")

    df, lo, hi = ref["df"], ref["min"][used], ref["max"][used]
    span = (hi - lo).replace(0, np.nan)
    qv = pd.Series(q)[used]
    out_of_range = [f for f in used if not lo[f] <= qv[f] <= hi[f]]
    qv_clipped = qv.clip(lo, hi)
    diffs = (df[used].sub(qv_clipped, axis=1).abs()).div(span, axis=1).fillna(0.0)     # constant features contribute 0
    mean_diff = diffs.mean(axis=1)
    sim = 1.0 - mean_diff
    order = sim.sort_values(ascending=False, kind="mergesort").index[:k]

    neighbours = []
    for idx in order:
        row = df.loc[idx]
        contrib = {f: round(float(diffs.loc[idx, f]), 4) for f in used}
        entry = {"project_id": int(row["Project_ID"]), "similarity": round(float(sim.loc[idx]), 4),
                 "closest_features": [f for f, _ in sorted(contrib.items(), key=lambda kv: kv[1])[:3]],
                 "most_different_features": [f for f, d in sorted(contrib.items(), key=lambda kv: -kv[1])[:3] if d > 0],
                 "feature_values": {f: float(row[f]) for f in used}, "normalized_differences": contrib}
        if include_synthetic_labels:
            entry["synthetic_label"] = str(row["Risk_Label"])
            entry["label_note"] = "Rule-derived synthetic label, not an observed project outcome."
        neighbours.append(entry)

    pct = {f: round(float((df[f] <= q[f]).mean() * 100), 1) for f in used}
    return {"method": "range_normalised_mean_absolute_difference", "reference_size": int(len(df)),
            "compared_features": used, "skipped_features": [f for f in feats if f not in q],
            "coverage": round(len(used) / len(feats), 3), "out_of_reference_range": out_of_range,
            "percentile_in_reference": pct, "neighbours": neighbours,
            "mean_similarity_top_k": round(float(sim.loc[order].mean()), 4), "notice": NOTICE}


def indicators_to_features(normalized_indicators: Iterable[Dict[str, Any]], kb=None) -> Dict[str, Any]:
    """Build a dataset-column keyed feature dict from normalised indicators.

    Only usable values are taken.  If one feature has conflicting values it is left out (ambiguous),
    and listed under ``"_conflicts"`` so the caller can report it.
    """
    from .knowledge_base import load_kb
    kb = kb or load_kb()
    vals: Dict[str, set] = {}
    for ind in normalized_indicators:
        col = kb.indicator_types[ind["type"]].get("dataset_column")
        if col and ind.get("usable"):
            vals.setdefault(col, set()).add(ind["value"])
    feats = {c: next(iter(v)) for c, v in vals.items() if len(v) == 1}
    conflicts = sorted(c for c, v in vals.items() if len(v) > 1)
    return {"features": feats, "conflicts": conflicts}
