# Implementation audit (written before any source change)

Audit date: 16 December 2026. Basis: the uploaded repository (git HEAD `dfcd2d2`), run in a Linux
workspace with Python 3.13, Node 22 and PostgreSQL 16.

## Baseline executed before changes

| Check | Result |
|---|---|
| Risk engine tests (`pytest`) | 72 passed |
| Frontend `npm ci && npm run build` | succeeded |
| `GET /health` on Backend_V2 | 200 |
| `GET /api/v1/health`, `/api/v1/projects` (what the frontend calls) | **404** |
| CORS preflight from `http://localhost:5173` | **405** (browser requests would be blocked) |
| Upload of a file named `../escape.docx` | **200, file written outside `uploads/`** (path traversal) |
| Text inside a DOCX table | **not extracted** |
| Delete a project that has a document | **500** |
| `DATABASE_URL=postgresql://...` with pinned SQLAlchemy 2.1.10 | **fails** (`No module named psycopg`; only psycopg2 is pinned) |
| `test_fabricated_evidence.py`, `test_invalid_references.py` | **crash** (`validate_evidence` has no `return`) |
| 3 DOCX/table evidence validation scripts + PDF validation script | passed |
| Live Gemini call | **BLOCKED** (workspace network does not allow the Gemini host) |

## Component status

| Component | Existing implementation | Status | Action |
|---|---|---|---|
| React frontend | `Frontend/src` (10 routes) | Partial: UI built, calls an API that does not exist | Preserve design, connect |
| FastAPI backend | `Backend_V2/app`: project, document, manual risk CRUD | Partial: no `/api/v1`, metrics, assessment, review, report | Extend |
| Legacy Flask backend | `Backend/app.py` | Mock only (`risk_level: "Medium"` hard-coded) | Keep, label as legacy |
| PostgreSQL | 3 tables via SQLAlchemy, no migrations, no table creation on start | Partial | Add tables and an additive migration |
| Gemini extraction | Command-line scripts in `Backend/llm_prototype` | Partial: not connected to the backend; one script uses a `D:\` path | Port into a backend service |
| PDF processing | page text | Working | Reuse |
| DOCX processing | backend: paragraphs only; prototype: tables and nested tables | Partial | Move the table handling into the backend |
| XLSX processing | values joined with `|` | Partial: cell references lost | Correct |
| Evidence validation | 3 prototype validators + 1 substring endpoint | Partial; one broken | Fix, unify in backend |
| Python risk engine | `Risk_Engine` (matcher, SEI, scoring, mitigation, similarity, metrics) | Working for 13 numeric dataset indicators; **no rule for document warning signals or operational metrics** | Extend inside the package |
| ML model | notebook; `scaler.pkl`; no `risk_model.pkl` | Experimental; labels synthetic | Audit, keep as baseline only |
| Historical similarity | `historical_similarity.py` | Working (numeric dataset features) | Preserve |
| Frontend/backend integration | none | Missing | Build |
| Testing | engine tests; ad-hoc scripts | Partial: no backend API, integration or UI tests | Expand |

## Discrepancy to note
The task brief quotes SVM 93.67% and Random Forest 85.33%. The notebook in the repository contains **no SVM**
and reports XGBoost 90.0%, Logistic Regression 88.0%, Random Forest 81.67%, Decision Tree 80.0%.

## Security
`Backend/llm_prototype/.env` holds a real Gemini API key. It is git-ignored but was inside the shared ZIP.
**Revoke and replace it.** It was not used during this work and is not in the delivered package.

## Plan (smallest safe set of changes)
1. Risk engine: add a shared input contract, document-signal and operational-metric rules (proposed, unapproved). No scoring logic in FastAPI.
2. Backend_V2: add `/api/v1`, safe upload, locator-preserving parsers, extraction + validation, metrics import, assessment runs, review history, report. Keep existing routes.
3. Frontend: same design; wire to the real API and add the missing screens.
4. Tests, pilot A/B/C experiment, documentation, clean ZIP.

## Status of these actions
This file records the state **before** the changes. What was done is in `04_IMPLEMENTATION.md`, results in `02_TEST_REPORT.md`.
