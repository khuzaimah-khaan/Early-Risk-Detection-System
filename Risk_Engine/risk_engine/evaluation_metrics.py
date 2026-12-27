"""Evaluation metrics (task: evaluation_metrics.py) - dependency-free (numpy only).

* confusion matrix, precision / recall / F1 (per class, macro, micro, weighted)
* severity agreement for ordered levels (exact, within-one, MAE, weighted kappa)
* set-based metrics for risk *matching* scenarios (which risks were expected vs found)

Division by zero yields 0.0 for precision/recall/F1 (the same convention as scikit-learn's
``zero_division=0``).  Results are plain Python types so they serialise to JSON.
"""
from __future__ import annotations

from typing import Any, Dict, Hashable, Iterable, List, Optional, Sequence

import numpy as np

DEFAULT_SEVERITY_ORDER = ["Low", "Medium", "High", "Critical"]


def _check(y_true: Sequence, y_pred: Sequence) -> None:
    if len(y_true) != len(y_pred):
        raise ValueError(f"y_true and y_pred differ in length ({len(y_true)} vs {len(y_pred)})")
    if len(y_true) == 0:
        raise ValueError("Cannot evaluate empty inputs")


def _labels(y_true: Sequence, y_pred: Sequence, labels: Optional[Sequence]) -> List:
    if labels is not None:
        return list(labels)
    try:
        return sorted(set(y_true) | set(y_pred))
    except TypeError:
        return list(dict.fromkeys(list(y_true) + list(y_pred)))


def confusion_matrix(y_true: Sequence, y_pred: Sequence, labels: Optional[Sequence] = None) -> Dict[str, Any]:
    """Rows = true class, columns = predicted class (same orientation as scikit-learn)."""
    _check(y_true, y_pred)
    labs = _labels(y_true, y_pred, labels)
    idx = {l: i for i, l in enumerate(labs)}
    m = np.zeros((len(labs), len(labs)), dtype=int)
    for t, p in zip(y_true, y_pred):
        if t in idx and p in idx:
            m[idx[t], idx[p]] += 1
    return {"labels": labs, "matrix": m.tolist()}


def _div(a: float, b: float) -> float:
    return float(a / b) if b else 0.0


def precision_recall_f1(y_true: Sequence, y_pred: Sequence, labels: Optional[Sequence] = None) -> Dict[str, Any]:
    """Per-class precision/recall/F1/support plus macro, micro and weighted averages."""
    cm = np.array(confusion_matrix(y_true, y_pred, labels)["matrix"])
    labs = _labels(y_true, y_pred, labels)
    tp = np.diag(cm).astype(float)
    fp = cm.sum(axis=0) - tp
    fn = cm.sum(axis=1) - tp
    support = cm.sum(axis=1)
    per = {}
    for i, l in enumerate(labs):
        p, r = _div(tp[i], tp[i] + fp[i]), _div(tp[i], tp[i] + fn[i])
        per[l] = {"precision": p, "recall": r, "f1": _div(2 * p * r, p + r), "support": int(support[i])}
    macro = {k: float(np.mean([per[l][k] for l in labs])) for k in ("precision", "recall", "f1")}
    w = support / support.sum() if support.sum() else np.zeros(len(labs))
    weighted = {k: float(sum(per[l][k] * w[i] for i, l in enumerate(labs))) for k in ("precision", "recall", "f1")}
    mp, mr = _div(tp.sum(), tp.sum() + fp.sum()), _div(tp.sum(), tp.sum() + fn.sum())
    micro = {"precision": mp, "recall": mr, "f1": _div(2 * mp * mr, mp + mr)}
    return {"labels": labs, "per_class": per, "macro": macro, "micro": micro, "weighted": weighted,
            "accuracy": _div(tp.sum(), cm.sum())}


def severity_agreement(y_true: Sequence[str], y_pred: Sequence[str], order: Sequence[str] = DEFAULT_SEVERITY_ORDER) -> Dict[str, Any]:
    """Agreement between two ordered severity ratings (e.g. reviewer vs engine).

    * ``exact_agreement`` / ``within_one_level``: share of items equal / at most one level apart
    * ``mean_absolute_level_error``: average number of levels apart
    * ``quadratic_weighted_kappa`` / ``linear_weighted_kappa``: chance-corrected agreement; ``None`` when undefined
      (e.g. both raters always give the same single level, so expected disagreement is zero)
    """
    _check(y_true, y_pred)
    pos = {lvl: i for i, lvl in enumerate(order)}
    bad = sorted({x for x in list(y_true) + list(y_pred) if x not in pos}, key=str)
    if bad:
        raise ValueError(f"Levels not in the severity order {list(order)}: {bad}")
    a = np.array([pos[x] for x in y_true])
    b = np.array([pos[x] for x in y_pred])
    n, k = len(a), len(order)
    d = np.abs(a - b)
    out = {"n": int(n), "order": list(order), "exact_agreement": float((d == 0).mean()),
           "within_one_level": float((d <= 1).mean()), "mean_absolute_level_error": float(d.mean())}
    obs = np.zeros((k, k))
    for i, j in zip(a, b):
        obs[i, j] += 1
    exp = np.outer(obs.sum(axis=1), obs.sum(axis=0)) / n
    for name, power in (("quadratic_weighted_kappa", 2), ("linear_weighted_kappa", 1)):
        w = (np.abs(np.subtract.outer(np.arange(k), np.arange(k))) / (k - 1)) ** power
        den = (w * exp).sum()
        out[name] = None if den == 0 else float(1 - (w * obs).sum() / den)
    return out


def evaluate_matching(expected: Dict[Hashable, Iterable[str]], predicted: Dict[Hashable, Iterable[str]],
                      universe: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """Set-based evaluation of risk matching over scenarios.

    ``expected``/``predicted`` map scenario id -> collection of risk ids.  Returns micro-averaged
    precision/recall/F1 plus the list of missed (FN) and unexpected (FP) risk ids per scenario.
    Scenario ids must be identical in both inputs.
    """
    if set(expected) != set(predicted):
        raise ValueError("expected and predicted must cover the same scenario ids")
    if not expected:
        raise ValueError("Cannot evaluate zero scenarios")
    tp = fp = fn = 0
    details = {}
    for sid in expected:
        e, p = set(expected[sid]), set(predicted[sid])
        tp, fp, fn = tp + len(e & p), fp + len(p - e), fn + len(e - p)
        details[sid] = {"missed": sorted(e - p), "unexpected": sorted(p - e)}
    prec, rec = _div(tp, tp + fp), _div(tp, tp + fn)
    extra: Dict[str, Any] = {}
    if universe is not None:          # all risk ids that could have been raised: enables TN-based rates
        labels = sorted(set(universe))
        tn = len(labels) * len(expected) - tp - fp - fn
        per = {}
        for lab in labels:
            t = sum(lab in set(expected[s]) and lab in set(predicted[s]) for s in expected)
            f_p = sum(lab not in set(expected[s]) and lab in set(predicted[s]) for s in expected)
            f_n = sum(lab in set(expected[s]) and lab not in set(predicted[s]) for s in expected)
            pr, rc = _div(t, t + f_p), _div(t, t + f_n)
            per[lab] = {"precision": pr, "recall": rc, "f1": _div(2 * pr * rc, pr + rc), "support": t + f_n}
        present = [l for l in labels if per[l]["support"]]
        extra = {"true_negatives": tn, "false_positive_rate": _div(fp, fp + tn), "false_negative_rate": _div(fn, fn + tp),
                 "per_class": per, "macro_f1": float(np.mean([per[l]["f1"] for l in present])) if present else 0.0,
                 "weighted_f1": _div(sum(per[l]["f1"] * per[l]["support"] for l in labels), tp + fn),
                 "category_coverage": _div(sum(per[l]["recall"] > 0 for l in present), len(present))}
    return {**extra, "scenarios": len(expected), "true_positives": tp, "false_positives": fp, "false_negatives": fn,
            "precision": prec, "recall": rec, "f1": _div(2 * prec * rec, prec + rec),
            "exact_scenarios": sum(1 for d in details.values() if not d["missed"] and not d["unexpected"]),
            "per_scenario": details}
