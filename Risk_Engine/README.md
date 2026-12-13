# Risk_Engine - Python risk-intelligence package (Ahsan's workstream)

Importable Python package the FastAPI backend calls to turn **extracted project indicators** into candidate risks,
SEI paths, 1-5 likelihood x impact scores, mitigation actions and a descriptive historical comparison.
It contains **no web framework and no UI**; it does not touch `Backend/` or `Frontend/`.

## Install and run (from this folder)
```bash
pip install -r requirements.txt          # numpy, pandas, openpyxl (+ scikit-learn, pytest for audit/tests)
pip install -e .                         # optional: makes `import risk_engine` work from anywhere
python -m pytest -q                      # tests
python -m risk_engine audit              # dataset audit -> outputs/dataset_audit/audit_report.{md,json}
python -m risk_engine demo --project-id 2            # assess one REAL dataset row (demo only)
python -m risk_engine assess --input examples/sample_request_response.json   # {"project":..,"indicators":[..]}
python scripts/generate_seed_data.py     # regenerate data/*.json from the workbook (only if the workbook changes)
```
The dataset is read from `../Dataset/Software_Project_Risk_DATASET.xlsx` (override: env `RISK_ENGINE_DATASET`).

## Backend handoff (Tayyaba)
```python
from risk_engine import assess_project
result = assess_project({"methodology": "Scrum", "phase": "Design"}, indicators)   # JSON-serialisable dict
```
`examples/fastapi_integration_example.py` is a working route (tested) and `examples/sample_request_response.json` a real request/response.
Input indicator fields: `indicator_id, type, value, unit?, description?, evidence_excerpt, document_id, document_name?, page?, section?, chunk_id?,
extraction_confidence (0-1), status (extracted|confirmed|needs_review|missing_information|rejected)`. `type` accepts the canonical name or an alias
(`data/indicators.json`). Output: `findings[]` (frontend `RiskFinding` field names + contract fields), `summary`, `data_gaps`, `indicator_issues`,
`limitations`, `historical_comparison`, `scoring_rule_version`, `bands_approved`.

## Files
| File | Purpose |
|---|---|
| `risk_engine/engine.py` | `assess_project()` - the one function the API calls |
| `indicator_matcher.py` | validate/normalise indicators; match to candidate risks by the reviewed trigger rules; data gaps, conflicts |
| `sei_mapper.py` | SEI class/element/attribute lookup; `mapped` / `mapped_pending_review` / `unverified_requires_review` |
| `scoring_engine.py` | likelihood x impact (1-5), bands, evidence gate, reviewer overrides, rationale |
| `mitigation_retriever.py` | reviewed actions per risk, phase/methodology filter, monitoring indicators |
| `historical_similarity.py` | descriptive nearest-project comparison with per-feature explanation |
| `evaluation_metrics.py` | confusion matrix, precision/recall/F1, severity agreement (weighted kappa), set-based matching metrics |
| `dataset_audit.py`, `dataset_io.py` | reproducible audit; workbook reader (auto-detects header row) |
| `knowledge_base.py` | loads + integrity-checks the seed data |
| `data/*.json` | seed data: risks, indicators, mitigations (verbatim RMMM text), SEI taxonomy + crosswalk, scoring config |
| `tests/` | unit/integration tests incl. checks against all 1,500 dataset rows |

## What needs a human decision (nothing here is silently final)
1. **Score bands** (Low 1-4, Medium 5-9, High 10-15, Critical 16-25) are `approved: false` in `data/scoring_config.json`. Findings carry `level_status: "provisional"` until approved; set `allow_provisional_levels: false` to withhold levels instead.
2. **Probability -> likelihood bins** (0.2/0.4/0.6/0.8) and the **minimum extraction confidence (0.5)** are my proposals, agree them with Tayyaba/supervisor.
3. **SEI crosswalk**: 5 of 8 risks have *proposed* mappings (`reviewed: false`); R06-R08 are intentionally unmapped. Taxonomy itself is verified against SEI-authored material (see `data/sei_taxonomy.json`); re-check against the primary CMU/SEI-93-TR-006 PDF.
4. **R07 / R08** have no likelihood rule in the workbook, so they are `Not assessed` unless a reviewer supplies one (`reviewer_inputs`).
5. Mitigation applicability (phase/methodology) is not in the source, so actions are unfiltered and flagged `applicability_status: "unspecified"`.
6. Seed text I authored (risk_event, impacts, evidence requirements) is marked `seed_pending_review`.

## Known limitations
* The dataset is rule-derived synthetic data (workbook methodology sheet); labels are reproducible from six features (audit section 3). Similarity is descriptive, never a failure probability.
* The pilot scenarios in `tests/fixtures` are authored from the same rules; they are unit fixtures, not an independent benchmark. The 30-50 scenario held-out benchmark still has to be built with the team.
* Not implemented (outside the work plan): ML prediction, document parsing, extraction, persistence, auth.
