import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from risk_engine.dataset_io import default_dataset_path, load_calculation_sheet, load_dataset
from risk_engine.knowledge_base import load_kb

needs_dataset = pytest.mark.skipif(not default_dataset_path().exists(), reason="dataset workbook not found")


@pytest.fixture(scope="session")
def kb():
    return load_kb()


@pytest.fixture(scope="session")
def df():
    return load_dataset()


@pytest.fixture(scope="session")
def calc():
    return load_calculation_sheet()


def ind(iid, typ, value, conf=0.9, status="extracted", doc="doc-1", excerpt="evidence text", page=1, **kw):
    d = {"indicator_id": iid, "type": typ, "value": value, "extraction_confidence": conf, "status": status,
         "document_id": doc, "evidence_excerpt": excerpt, "page": page}
    d.update(kw)
    return d
