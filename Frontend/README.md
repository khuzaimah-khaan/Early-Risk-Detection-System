# Early Risk — API-driven frontend (v3)

A React + TypeScript frontend for the Early Risk software-project risk assessment system.

## Important architecture boundary

This repository is a **presentation and workflow client**, not a second risk engine. It does not contain the dataset, train or run ML models, parse documents, implement SEI/Pressman taxonomies, calculate likelihood-impact scores, retrieve research, or generate mitigations. Those capabilities belong to backend services. The UI renders backend responses and submits user actions.

The interface keeps these concepts distinct:

- Evidence-based candidate risk findings and their source document/page/section.
- Taxonomy mapping and mapping verification state (e.g. SEI path returned by the backend).
- Likelihood, impact, risk score and assessment rationale.
- Evidence/extraction confidence and human review state.
- Experimental dataset/ML output and its model/version/limitations.
- Risk-specific recommendations with research provenance and applicability rationale.

The frontend does not seed sample projects or sample findings. If the API is unavailable or returns no data, the UI shows an explicit error or empty state rather than fabricated metrics.

## Requirements

- Node.js 20 or newer
- npm 10 or compatible
- FastAPI backend reachable from the browser

## Run locally

1. Extract the ZIP.
2. Open the `early-risk-frontend` folder in VS Code.
3. In the VS Code terminal run:

   ```bash
   npm install
   ```

4. Copy `.env.example` to `.env` and set the API URL:

   ```env
   VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
   ```

5. Start the frontend:

   ```bash
   npm run dev
   ```

6. Open the URL printed by Vite (normally http://localhost:5173).

## Backend contract currently assumed by the UI

| Capability | Method and path |
|---|---|
| List projects | `GET /projects` |
| Create project | `POST /projects` |
| List project documents | `GET /projects/{project_id}/documents` |
| Submit structured project snapshot | `POST /projects/{project_id}/metrics` |
| Upload multiple documents | `POST /projects/{project_id}/documents` (multipart `files`, `category`) |
| Latest assessment | `GET /projects/{project_id}/assessments/latest` |
| Start assessment | `POST /projects/{project_id}/assessments` |
| Assessment risk list (fallback) | `GET /assessments/{assessment_id}/risks` |
| Human review | `POST /risks/{risk_id}/review` |
| Project report | `GET /projects/{project_id}/report` |

These paths are frontend integration assumptions based on the project's earlier API outline. Confirm them with the backend owner before integration. The frontend expects JSON fields documented in `src/types.ts`; adjust the adapter in `src/api.ts` to match the final Pydantic response schemas. If the backend returns a different envelope, update `unwrap()` or the relevant method.

## Recommendation engine contract — required backend discussion

The UI can display risk-specific recommendations nested in `findings[].recommendations[]`. Each recommendation should ideally include:

- recommendation ID, action, rationale for this particular project/risk;
- priority, effort, owner role, expected outcome and monitoring metric;
- supporting source list: title, authors, year, source type, DOI/URL;
- a short explanation of why each source is relevant and any applicability limitations.

Do not claim the engine searched or reviewed *all* research ever published. The backend should disclose search scope, indexed sources, retrieval date, query, ranking/relevance method and gaps. A paper's presence does not prove that its proposed intervention will work in this project.

## Document coverage and evidence requirements

Users can also submit a quick project snapshot (team size, requirements count/changes, duration, budget, technology stack, dependencies and rough notes) when formal documents are incomplete. Document category is optional metadata/guidance, not an analysis restriction. The backend should process relevant content across uploaded document types and preserve document ID, filename, page, section, excerpt/chunk reference, extraction confidence and review state. It should distinguish absent evidence, contradictory evidence, unclear statements and confirmed risk evidence. Missing information alone must not become a risk finding.

## Before final demonstration

- Agree endpoint paths, payloads and error formats with the backend team.
- Confirm assessment status lifecycle and implement polling/SSE/WebSocket if the backend is asynchronous.
- Confirm authentication/authorization and CORS policy.
- Confirm file size/type limits and upload progress/retry behaviour.
- Confirm SEI source/version and exact taxonomy mapping fields.
- Confirm the approved likelihood-impact method and risk thresholds.
- Keep ML outputs clearly labelled experimental until the dataset/labels and evaluation limitations are addressed.
- Add frontend unit/integration/E2E tests against the final API contract.
- Test a rough/partial document, multi-document conflict, no-evidence case, unsupported file, failed extraction and long document.

## Scripts

- `npm run dev` — local development server
- `npm run typecheck` — TypeScript checks
- `npm run build` — typecheck and production build
- `npm run preview` — preview production build
