"""Read the project workbook (Dataset/Software_Project_Risk_DATASET.xlsx).

The 'Dataset' sheet has title rows above the real header, so the header row is *detected*
(first row whose first cell is ``Project_ID``) instead of being hard-coded.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .knowledge_base import KnowledgeBase, load_kb

DATASET_FILENAME = "Software_Project_Risk_DATASET.xlsx"
EXPECTED_COLUMNS = ["Project_ID", "KSLOC", "CPLX", "Effort_PM", "Duration_Months", "Capability_Index",
                    "Requirements_Change_Count", "Schedule_Pressure_Index", "Team_Size", "Defect_Count",
                    "Defect_Density", "Defect_Resolution_Rate", "Defect_Trend", "Risk_Level", "Risk_Label"]
FEATURE_COLUMNS = EXPECTED_COLUMNS[1:13]
DATASET_DOC_NAME = DATASET_FILENAME


class DatasetError(RuntimeError):
    pass


def default_dataset_path() -> Path:
    """$RISK_ENGINE_DATASET, else <repo>/Dataset/Software_Project_Risk_DATASET.xlsx (repo root = parent of Risk_Engine)."""
    env = os.environ.get("RISK_ENGINE_DATASET")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "Dataset" / DATASET_FILENAME


def _read_sheet(path: Path, sheet: str, first_header_cell: str) -> pd.DataFrame:
    if not path.exists():
        raise DatasetError(f"Dataset not found at {path}. Set RISK_ENGINE_DATASET or pass an explicit path.")
    raw = pd.read_excel(path, sheet_name=sheet, header=None)
    hits = raw.index[raw.iloc[:, 0].astype(str).str.strip() == first_header_cell]
    if len(hits) == 0:
        raise DatasetError(f"Could not find a '{first_header_cell}' header row in sheet '{sheet}'.")
    h = hits[0]
    df = raw.iloc[h + 1:].copy()
    df.columns = [str(c).strip() for c in raw.iloc[h]]
    df = df.loc[:, [c for c in df.columns if c and c != "nan"]].dropna(how="all").reset_index(drop=True)
    return df


def load_dataset(path: Optional[os.PathLike] = None) -> pd.DataFrame:
    """Load the 'Dataset' sheet with proper dtypes; validates the expected columns."""
    p = Path(path) if path else default_dataset_path()
    df = _read_sheet(p, "Dataset", "Project_ID")
    missing = [c for c in EXPECTED_COLUMNS if c not in df.columns]
    if missing:
        raise DatasetError(f"Dataset sheet is missing expected columns: {missing}")
    df = df[EXPECTED_COLUMNS].copy()
    for c in EXPECTED_COLUMNS[:-1]:
        df[c] = pd.to_numeric(df[c], errors="raise")
    for c in ("Project_ID", "CPLX", "Capability_Index", "Requirements_Change_Count", "Team_Size", "Defect_Count", "Defect_Trend", "Risk_Level"):
        df[c] = df[c].astype(int)
    df["Risk_Label"] = df["Risk_Label"].astype(str).str.strip()
    return df


def load_calculation_sheet(path: Optional[os.PathLike] = None) -> pd.DataFrame:
    """Load the workbook's own per-project Probability/Impact/RE columns (for cross-checking)."""
    p = Path(path) if path else default_dataset_path()
    df = _read_sheet(p, "Risk_Calculation_Engine", "Project_ID")
    df = df[[c for c in df.columns if c.startswith(("Project_ID", "Prob_", "Impact_", "RE_", "Overall", "Risk_Label"))]]
    for c in df.columns:
        if c != "Risk_Label":
            df[c] = pd.to_numeric(df[c], errors="raise")
    df["Project_ID"] = df["Project_ID"].astype(int)
    return df.dropna(subset=["Project_ID"]).reset_index(drop=True)


def row_to_indicators(row: "pd.Series | Dict[str, Any]", kb: Optional[KnowledgeBase] = None,
                      document_name: str = DATASET_DOC_NAME) -> List[Dict[str, Any]]:
    """Turn one dataset row into extracted-indicator dicts (the engine's input contract).

    These are structured records, not text extractions, so ``extraction_confidence`` is 1.0 and
    the evidence points at the workbook row.  Use only for demos/tests - the output is flagged
    ``input_source = dataset_row`` by the CLI so it is never mistaken for a document assessment.
    """
    kb = kb or load_kb()
    pid = int(row["Project_ID"])
    out = []
    for spec in kb.indicator_types.values():
        col = spec.get("dataset_column")
        if not col or col not in row or pd.isna(row[col]):
            continue
        out.append({
            "indicator_id": f"ds{pid}-{spec['type']}", "type": spec["type"], "value": float(row[col]),
            "description": f"{spec['name']} (dataset)", "document_id": f"dataset:{DATASET_FILENAME}",
            "document_name": document_name, "section": f"Dataset sheet, Project_ID {pid}",
            "evidence_excerpt": f"{col} = {row[col]} (Project_ID {pid})",
            "extraction_confidence": 1.0, "status": "extracted"})
    return out
