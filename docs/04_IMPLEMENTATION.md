# Implementation record

Every change made on 16 December 2026. "Area owner" is the team member responsible for that area under
the project brief. **The changes below were produced with an AI assistant**; each owner should read,
run and understand their part before presenting it, and check the university's rules on AI assistance.

## Risk engine (area owner: Ahsan)

| # | Implementation | Files | How it was checked | Limits |
|---|---|---|---|---|
| E1 | Shared input contract `assessment-input-1.0`: metrics, assertions, validation | `schemas.py` | `test_unified.py` | |
| E2 | One entry point `assess()` for metrics, documents or both; labels findings Document-derived, Metric-derived or Combined | `unified.py` | `test_unified.py` | |
| E3 | Derived ratios with formula and reason when unavailable (overdue, blocked, progress shortfall, testing shortfall, workload, defect resolution) | `unified.py` | `test_unified.py` | A ratio can mix values saved on different dates |
| E4 | Four new risks R09 schedule delay, R10 dependencies, R11 testing and quality, R12 overload; extra R03 triggers | `data/operational_rules.json` | unit tests | Thresholds are **proposed**, not from literature. No mitigations yet |
| E5 | Document signals: only validated statements; hypothetical ignored; negated and contradictory flagged; signal-only risks are not scored | `indicator_matcher.py`, `scoring_engine.py` | unit and API tests | |
| E6 | Reviewer can set likelihood and impact | `engine.py` | `test_reviewer_can_rate_an_unscored_risk` | |
| E7 | SEI mappings for R09-R12 | crosswalk in `operational_rules.json` | unit tests | **No mapping has been reviewed** |
| E8 | Similarity ignores duplicate reference rows | `historical_similarity.py` | existing tests | Needs 3 or more comparable numeric features, so it often does not run |
| E9 | Evaluation: false positive and negative rates, per class, macro and weighted F1, category coverage | `evaluation_metrics.py` | used by the pilot | |

The original eight risks, their 24 mitigations and the 72 original tests are unchanged in behaviour.

## Backend (area owner: Tayyaba)

| # | Implementation | Files | How it was checked | Limits |
|---|---|---|---|---|
| B1 | Configuration from environment, `.env.example` | `core/config.py` | tests | |
| B2 | New tables: metric snapshots, extracted indicators, assessment runs, findings, review events; additive migration | `models/`, `db/migrate.py` | run on the baseline database | Not a full migration tool; no downgrade |
| B3 | Safe upload: name sanitising, type and content check, size and zip limits, duplicates refused | `services/storage.py` | API tests | No virus scan |
| B4 | PDF, DOCX (including tables) and XLSX parsing into located chunks | `services/*_parser.py` | API tests | No OCR; XLSX assumes headers in row 1 |
| B5 | Gemini extraction with a fixed schema, batching, retries, guard against instructions inside documents | `services/extraction.py` | tests with a replayed model | **Live model not verified** |
| B6 | Evidence validation: document, location, excerpt and number must exist in the parsed text | `services/evidence_validation.py` | 6 rejection tests | Proves the quote exists, **not** that it supports the claim |
| B7 | Import from CSV, XLSX, JSON, Microsoft Project XML; Jira CSV; column mapping; preview | `services/metrics_import.py` | `test_import.py` | Hand-made samples only; no `.mpp`; no Jira REST connection |
| B8 | Assessment orchestration with statuses; engine is called, never re-implemented; history kept | `services/assessment_service.py` | API tests | In-process background task; two simultaneous starts could both run |
| B9 | `/api/v1` routes: health, dashboard, projects, documents, metrics, assessments, risks, review, report | `api/v1.py` | API tests | **No login or permissions** |
| B10 | CORS, readable validation errors, hidden internal errors, stale runs closed at start | `main.py` | API tests | |
| B11 | Old routes kept; no server paths in responses; project delete no longer crashes | `api/document.py`, `api/project.py` | API tests | |
| B12 | Fixed the prototype validator that returned nothing | `Backend/llm_prototype/evidence_validator.py` | 5 scripts pass | |

## Frontend (area owner: Khuzaimah Khan)

The layout, navigation and styling were kept.

| # | Implementation | Screen | How it was checked |
|---|---|---|---|
| F1 | Real statistics | Overview | E2E-11 |
| F2 | Phase field on new project | Projects | E2E-01 |
| F3 | Metrics import with mapping, preview, confirm; manual entry; saved values with source | Project detail | E2E-02 |
| F4 | Upload restricted to supported types, per-file errors, Analyse, statements with validation result, delete | Documents | E2E-03, 04, 13 |
| F5 | Run status with polling, data gaps, limitations, versions, similarity | Assessments | E2E-05 |
| F6 | Source labels | Risk register | E2E-06 |
| F7 | Score, factors, metrics, SEI warning, evidence, mitigation, review with optional scores and history | Risk detail | E2E-07, 08, 09 |
| F8 | Mitigations from the knowledge base | Recommendations | E2E-12 |
| F9 | Readable report, print to PDF, JSON download | Reports | E2E-10 |

New components are in `components.tsx`; `app.tsx`, `api.ts`, `types.ts` were edited.

## ML audit and experiments

| # | Implementation | Files | Result |
|---|---|---|---|
| M1 | Re-run with validation-based selection and leakage feature sets | `ML_Model/audit_model.py`, `audit_results.md` | XGBoost 89.0% test with all columns; 33-38% with independent columns only (chance is 33%) |
| M2 | Check of quoted accuracies | same | XGBoost 90.00% reproduces; SVM 93.67% does not (79-88%) |
| M3 | Pilot kit: 36 invented scenarios, annotation sheet, runner with Cohen's kappa | `evaluation/` | Harness works; **research question not answered** |
