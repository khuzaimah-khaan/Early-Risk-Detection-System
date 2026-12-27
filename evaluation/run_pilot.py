"""Experiments A (metrics only), B (documents only), C (combined) on the scenario set.

    python run_pilot.py                               # harness check against the AI draft labels
    python run_pilot.py ann1.csv ann2.csv             # against filled-in independent annotations
    python run_pilot.py --template                    # (re)write annotation_template.csv

Document statements are the hand-written "perfect extraction" list: Gemini is NOT being tested, so
evidence validity is not measured here.
"""
import argparse
import csv
import json
from pathlib import Path

from risk_engine import assess
from risk_engine.evaluation_metrics import evaluate_matching, severity_agreement

from scenarios import S

HERE = Path(__file__).parent
RISKS = [f"R{i:02d}" for i in range(1, 13)] + ["OTHER"]
NAMES = ["very large size", "high complexity", "requirements volatility", "schedule compression", "low capability",
         "defect density", "defect backlog", "rising defect trend", "schedule delay", "unresolved dependencies",
         "testing/release quality", "resource overload", "any other risk"]
LEVEL = {"L": "Low", "M": "Medium", "H": "High", "C": "Critical"}
ARMS = {"A structured only": ("metrics",), "B documents only": ("documents",), "C combined": ("metrics", "documents")}


def engine_input(s: dict) -> dict:
    indicators = [{"indicator_id": f"{s['id']}-{n}", "type": kind, "assertion": assertion, "value": value,
                   "document_id": s["id"], "document_name": s["id"], "evidence_excerpt": s["text"],
                   "evidence_status": "VALIDATED", "source_location": "scenario"}
                  for n, (kind, assertion, value) in enumerate(s["statements"])]
    return {"schema_version": "assessment-input-1.0", "project_id": s["id"], "assessment_id": s["id"],
            "project_metrics": {k: {"value": v} for k, v in s["metrics"].items()}, "document_indicators": indicators}


def read_annotation(path: str) -> dict:
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = {r["scenario_id"]: r for r in csv.DictReader(handle)}
    missing = [s["id"] for s in S if s["id"] not in rows]
    if missing:
        raise SystemExit(f"{path}: scenarios missing: {missing}")
    out = {}
    for ident, row in rows.items():
        out[ident] = {}
        for risk in RISKS:
            cell = (row.get(risk) or "").strip().upper()
            if cell:
                if cell not in LEVEL:
                    raise SystemExit(f"{path}: {ident} {risk}: use L, M, H, C or leave blank (got '{cell}')")
                out[ident][risk] = cell
    if not any(out.values()):
        raise SystemExit(f"{path} has no labels filled in.")
    return out


def cohen_kappa(a: dict, b: dict) -> float:
    pairs = [(r in a[s["id"]], r in b[s["id"]]) for s in S for r in RISKS]
    n = len(pairs)
    po = sum(x == y for x, y in pairs) / n
    pa, pb = sum(x for x, _ in pairs) / n, sum(y for _, y in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def evaluate(labels: dict) -> dict:
    out = {}
    for arm, sources in ARMS.items():
        predicted, levels, needs_review = {}, {}, 0
        for s in S:
            findings = assess(engine_input(s), sources=sources, include_similarity=False)["findings"]
            predicted[s["id"]] = [f["risk_id"] for f in findings]
            needs_review += sum(f["assessment_status"] != "assessed" for f in findings)
            levels.update({(s["id"], f["risk_id"]): f["level"] for f in findings if f["level"] != "Not assessed"})
        expected = {k: list(v) for k, v in labels.items()}
        match = evaluate_matching(expected, predicted, universe=RISKS)
        rated = [(LEVEL[labels[i][r]], level) for (i, r), level in levels.items() if r in labels[i]]
        out[arm] = {"matching": match, "findings": sum(map(len, predicted.values())), "findings_needing_review": needs_review,
                    "severity": severity_agreement([a for a, _ in rated], [b for _, b in rated]) if rated else None,
                    "severity_pairs": len(rated), "predicted": predicted}
    return out


def table(results: dict) -> list[str]:
    lines = ["| Experiment | Precision | Recall | F1 | FPR | FNR | Category coverage | Severity exact | Findings | Need review |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for arm, r in results.items():
        m, sev = r["matching"], r["severity"]
        exact = f"{sev['exact_agreement']:.2f} (n={r['severity_pairs']})" if sev else "n/a"
        lines.append(f"| {arm} | {m['precision']:.2f} | {m['recall']:.2f} | {m['f1']:.2f} | "
                     f"{m['false_positive_rate']:.3f} | {m['false_negative_rate']:.2f} | {m['category_coverage']:.2f} | "
                     f"{exact} | {r['findings']} | {r['findings_needing_review']} |")
    return lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("annotations", nargs="*")
    parser.add_argument("--template", action="store_true")
    args = parser.parse_args()
    if args.template:
        with open(HERE / "annotation_template.csv", "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["scenario_id", "document_text", "metrics"] + RISKS)
            for s in S:
                writer.writerow([s["id"], s["text"], "; ".join(f"{k}={v}" for k, v in s["metrics"].items())] + [""] * len(RISKS))
        print("Columns:", ", ".join(f"{r}={n}" for r, n in zip(RISKS, NAMES)))
        return
    if args.annotations:
        sets = {Path(p).name: read_annotation(p) for p in args.annotations}
        lines = [f"# Pilot against {len(sets)} annotation file(s)", ""]
        if len(sets) == 2:
            lines += [f"Inter-annotator agreement (Cohen's kappa, presence of a risk): {cohen_kappa(*sets.values()):.2f}", ""]
        target = HERE / "results_annotated.md"
    else:
        sets = {"AI draft labels": {s["id"]: s["draft"] for s in S}}
        lines = ["# HARNESS CHECK ONLY. Do not quote these numbers as results.", "",
                 "The labels were drafted by the AI that helped write the rules, the extraction is assumed perfect, and the "
                 "36 scenarios are invented. Combined recall cannot be lower than either single source by construction.", ""]
        target = HERE / "harness_check.md"
    for name, labels in sets.items():
        results = evaluate(labels)
        lines += [f"## Against {name}", ""] + table(results) + [""]
        if not args.annotations:
            (HERE / "harness_check.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    target.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
