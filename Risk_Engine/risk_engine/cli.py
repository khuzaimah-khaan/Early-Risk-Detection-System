"""Command line: ``python -m risk_engine {assess,demo,audit}``."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import assess_project
from .dataset_io import load_dataset, row_to_indicators


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="risk_engine", description="Early Risk Detection System - risk engine")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("assess", help="assess a JSON file: {\"project\": {...}, \"indicators\": [...]}")
    a.add_argument("--input", required=True)
    a.add_argument("--output")
    a.add_argument("--no-similarity", action="store_true")
    d = sub.add_parser("demo", help="assess one real dataset row (demo only - NOT a document assessment)")
    d.add_argument("--project-id", type=int, required=True)
    d.add_argument("--dataset")
    d.add_argument("--output")
    u = sub.add_parser("audit", help="run the dataset audit and save the reports")
    u.add_argument("--dataset")
    u.add_argument("--out-dir")
    args = ap.parse_args(argv)

    if args.cmd == "assess":
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = assess_project(payload.get("project"), payload.get("indicators", []), include_similarity=not args.no_similarity)
    elif args.cmd == "demo":
        df = load_dataset(args.dataset)
        row = df[df.Project_ID == args.project_id]
        if row.empty:
            print(f"Project_ID {args.project_id} not found (valid: 1-{int(df.Project_ID.max())})", file=sys.stderr)
            return 2
        row = row.iloc[0]
        result = assess_project({}, row_to_indicators(row), include_similarity=True)
        result["input_source"] = "dataset_row"
        result["input_source_note"] = "DEMO: indicators come from a structured dataset row, not from extracted project documents."
    else:
        from .dataset_audit import run_audit
        run_audit(args.dataset, args.out_dir)
        return 0
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        print(text)
    return 0
