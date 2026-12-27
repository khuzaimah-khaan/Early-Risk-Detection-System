# Integration and API contract

Generated from the running application (`/openapi.json`) and from real responses of the end-to-end run.
The interactive version is at `http://127.0.0.1:8000/docs`.

## Data flow

```
React -> FastAPI /api/v1 -> parse file into located chunks -> Gemini (statements only)
      -> evidence validation -> ExtractedIndicator rows
      -> metrics import/entry -> MetricSnapshot rows
      -> build one input (schema assessment-input-1.0) -> risk_engine.assess()
      -> AssessmentRun + RiskFinding rows -> React -> ReviewEvent rows -> report
```

The backend never computes a match or a score itself; `services/assessment_service.py` calls the `risk_engine` package.

## Endpoints

`*` = required field.

| Method | Path | Request body |
|---|---|---|
| GET | `/api/v1/health` |  |
| GET | `/api/v1/projects` |  |
| POST | `/api/v1/projects` | `name`*, `description`, `domain`, `methodology`, `phase` |
| GET | `/api/v1/projects/{project_id}` |  |
| PUT | `/api/v1/projects/{project_id}` | `name`, `description`, `domain`, `methodology`, `phase`, `status` |
| GET | `/api/v1/dashboard` |  |
| GET | `/api/v1/projects/{project_id}/documents` |  |
| POST | `/api/v1/projects/{project_id}/documents` | multipart: `files`*, `category` |
| GET | `/api/v1/documents/{document_id}` |  |
| DELETE | `/api/v1/documents/{document_id}` |  |
| GET | `/api/v1/documents/{document_id}/indicators` |  |
| POST | `/api/v1/documents/{document_id}/extract` |  |
| GET | `/api/v1/projects/{project_id}/metrics` |  |
| POST | `/api/v1/projects/{project_id}/metrics` | JSON object of metric and context fields |
| DELETE | `/api/v1/projects/{project_id}/metrics/{snapshot_id}` |  |
| POST | `/api/v1/projects/{project_id}/metrics/import/preview` | multipart: `file`*, `as_of`, `date_order`, `mapping` |
| POST | `/api/v1/projects/{project_id}/metrics/import` | multipart: `file`*, `as_of`, `date_order`, `mapping` |
| POST | `/api/v1/projects/{project_id}/assessments` |  |
| GET | `/api/v1/projects/{project_id}/assessments` |  |
| GET | `/api/v1/projects/{project_id}/assessments/latest` |  |
| GET | `/api/v1/assessments/{assessment_id}` |  |
| GET | `/api/v1/assessments/{assessment_id}/risks` |  |
| GET | `/api/v1/risks/{risk_id}` |  |
| GET | `/api/v1/risks/{risk_id}/mitigations` |  |
| POST | `/api/v1/risks/{risk_id}/review` | `review_status`*, `reviewer_note`, `likelihood`, `impact` |
| GET | `/api/v1/projects/{project_id}/report` |  |

The older un-versioned routes (`/projects`, `/documents`, `/risk-assessments`) still work.

## Errors

Every error is `{"detail": "readable text"}`.

| Code | Meaning |
|---|---|
| 400 | Unsupported, empty or unreadable file |
| 404 | Unknown id |
| 409 | Duplicate upload, assessment already running, or project has risk records |
| 413 | File above MAX_UPLOAD_MB |
| 422 | Invalid field, import that yields no metric, or nothing to assess |
| 502 | Gemini call or its output failed |
| 503 | Gemini not configured, or database unreachable |
| 500 | Unhandled error; details go to the server log only |

## Statuses

- Assessment: PENDING, PROCESSING, COMPLETED, REQUIRES_REVIEW, FAILED
- Review: PENDING_REVIEW, CONFIRMED, REJECTED, NEEDS_MORE_INFORMATION
- Finding: assessed, requires_review, not_assessed
- Evidence: VALIDATED or REJECTED (with a reason code)

## Real request and response examples

Lists are cut to their first item.

### POST /api/v1/projects (request)

```json
{
  "name": "Demo portal",
  "methodology": "Agile",
  "phase": "Development"
}
```

### GET /api/v1/health

```json
{
  "status": "healthy",
  "database": "connected",
  "gemini_configured": false
}
```

### GET /api/v1/dashboard

```json
{
  "projects": 1,
  "assessed_projects": 1,
  "latest_findings": 5,
  "awaiting_review": 3,
  "by_level": {
    "Critical": 1,
    "High": 1,
    "Medium": 2,
    "Low": 0,
    "Not assessed": 1
  },
  "statements_extracted": 4,
  "statements_validated": 4,
  "evidence_validity_pct": 100.0
}
```

### GET /api/v1/projects/1/documents

```json
[
  {
    "id": "1",
    "project_id": "1",
    "file_name": "status_report.pdf",
    "file_type": ".pdf",
    "category": "Other / Unknown",
    "status": "PARSED",
    "uploaded_at": "2026-12-16T15:42:01.971689+00:00",
    "pages": 2,
    "sheets": null,
    "error": null,
    "extraction_status": "COMPLETED",
    "extraction_error": null,
    "indicators_validated": 4,
    "indicators_rejected": 0
  }
]
```

### GET /api/v1/documents/1/indicators (replayed model)

```json
{
  "document_id": "1",
  "extraction_status": "COMPLETED",
  "extraction": {
    "model": "REPLAY-not-gemini",
    "schema_version": "extraction-1.0",
    "at": "2026-12-16T15:42:02.132707+00:00",
    "error": null
  },
  "indicators": [
    {
      "document_id": "1",
      "type": "unapproved_requirements",
      "assertion": "observed",
      "description": "Final approval of the remaining requirements is still awaited.",
      "chunk_id": "p1",
      "evidence_excerpt": "Final approval of the remaining requirements is still awaited.",
      "extraction_confidence": 0.9,
      "uncertainty": "",
      "dependencies": [],
      "missing_information": [],
      "requires_review": false,
      "value": null,
      "evidence_status": "VALIDATED",
      "rejection_reason": null,
      "page": 1,
      "section": null,
      "source_location": "Page 1",
      "indicator_id": "D1-1",
      "document_name": "status_report.pdf"
    },
    "... 3 more"
  ]
}
```

### GET /api/v1/assessments/1

```json
{
  "id": "1",
  "project_id": "1",
  "status": "REQUIRES_REVIEW",
  "error": null,
  "created_at": "2026-12-16T15:42:02.462971+00:00",
  "completed_at": "2026-12-16T15:42:02.715137+00:00",
  "summary": "5 candidate risk(s) identified; 1 could not be fully scored and need a reviewer. 7 data gap(s).",
  "versions": {
    "input_schema": "assessment-input-1.0",
    "extraction_schema": "extraction-1.0",
    "engine": "0.1.0",
    "knowledge_base": "kb-0.1.0",
    "scoring_rules": "sr-0.1.0-proposed",
    "operational_rules": "op-0.1.0-proposed",
    "model": "REPLAY-not-gemini"
  },
  "historical_comparison": null,
  "historical_comparison_note": "Historical comparison not run: Only 2 comparable feature(s) ['Requirements_Change_Count', 'Defect_Resolution_Rate']; at least 3 are required.",
  "excluded_indicators": [
    {
      "indicator_id": "D1-4",
      "type": "schedule_delay_reported",
      "reason": "Hypothetical statement, not an observed warning.",
      "description": "If the vendor is late the release could slip.",
      "excerpt": "If the vendor is late the release could slip."
    }
  ],
  "indicator_issues": [],
  "metric_analysis": {
    "derived": [
      {
        "indicator_type": "requirements_change_count",
        "value": 1,
        "calculation": "recorded value",
        "metrics": [
          {
            "name": "requirement_changes",
            "label": "Requirement changes",
            "value": 1,
            "source": "jira_export.csv",
            "measured_at": "2026-12-16"
          }
        ]
      },
      "... 6 more"
    ],
    "unavailable": [
      {
        "indicator": "defect_density",
        "reason": "Missing ksloc."
      }
    ]
  },
  "processing_notes": [],
  "documents": [
    {
      "document_id": "1",
      "file_name": "status_report.pdf",
      "indicators": 4,
      "rejected": 0,
      "outcome": "analysed"
    }
  ],
  "bands_approved": false,
  "model_output": {
    "label": "Not used",
    "model_name": "ML notebook (experimental, synthetic labels)",
    "notice": "Scores come from the transparent rule engine, not from a trained model."
  },
  "findings": [
    "see next example"
  ]
}
```

### POST /api/v1/risks/{id}/review (request)

```json
{
  "review_status": "Confirmed",
  "reviewer_note": "Checked against the board."
}
```

### GET /api/v1/risks/1

```json
{
  "id": "1",
  "risk_id": "R09",
  "title": "Schedule delay",
  "summary": "Delivery dates slip because work is behind plan.",
  "risk_event": "Delivery dates slip because work is behind plan.",
  "category": "Schedule",
  "category_code": "SD",
  "status": "Confirmed",
  "assessment_status": "assessed",
  "level": "Critical",
  "risk_level": "Critical",
  "level_status": "provisional",
  "likelihood": 4,
  "impact": 4,
  "score": 16,
  "confidence": 0.9,
  "rationale": "Schedule delay: overdue_task_ratio = 0.2143 falls in proposed band '20% to < 35% overdue' -> likelihood 4, impact 4; score = 4 x 4 = 16 -> Critical (PROVISIO...",
  "review_reasons": [],
  "assessment_basis": "operational_bands",
  "scoring_inputs": {
    "metric_indicator": "overdue_task_ratio",
    "observed_values": [
      0.2143
    ],
    "band": "20% to < 35% overdue"
  },
  "scoring_rule_version": "sr-0.1.0-proposed",
  "bands_approved": false,
  "sei_class": "Program Constraints",
  "sei_element": "Resources",
  "sei_attribute": "Schedule",
  "sei_path": "Program Constraints > Resources > Schedule",
  "sei_mapping_status": "mapped_pending_review",
  "sei_mapping_note": "Resources > Schedule. (Proposed mapping; not yet reviewed.)",
  "potential_consequences": [
    "Late delivery",
    "... 1 more"
  ],
  "potential_impacts": [
    "Late delivery",
    "... 1 more"
  ],
  "contributing_factors": [
    "At least 10% of planned tasks are overdue",
    "... 1 more"
  ],
  "matched_factors": [
    {
      "factor_id": "F-R09-1",
      "label": "At least 10% of planned tasks are overdue",
      "role": "trigger",
      "operator_kind": "metric",
      "indicator_id": "metric-overdue_task_ratio",
      "indicator_type": "overdue_task_ratio",
      "observed_value": 0.2143,
      "unit": "ratio",
      "condition": "overdue_task_ratio = 0.2143 (>= 0.1)"
    },
    "... 1 more"
  ],
  "evidence": [
    {
      "id": "R09-ev1",
      "indicator_id": "metric-overdue_task_ratio",
      "document_id": "project-metrics",
      "document_name": "jira_export.csv",
      "page": null,
      "section": "Structured project metrics",
      "chunk_id": null,
      "excerpt": "overdue_tasks = 3; planned_tasks = 14  ->  overdue_task_ratio = 0.2143",
      "confidence": null,
      "status": "extracted",
      "source_type": "metric",
      "calculation": "overdue_tasks / planned_tasks"
    },
    "... 1 more"
  ],
  "recommendations": [],
  "corroboration_notes": [],
  "source_label": "Combined",
  "metrics_used": [
    {
      "name": "overdue_tasks",
      "label": "Overdue tasks",
      "value": 3,
      "source": "jira_export.csv",
      "measured_at": "2026-12-16"
    },
    "... 1 more"
  ],
  "mitigation_status": "UNAVAILABLE_REQUIRES_REVIEW",
  "assessment_id": "1",
  "project_id": "1",
  "review_status": "CONFIRMED",
  "review_history": [
    {
      "id": "1",
      "decision": "CONFIRMED",
      "note": "Checked against the board.",
      "previous_status": "PENDING_REVIEW",
      "new_status": "CONFIRMED",
      "previous_scores": {
        "likelihood": 4,
        "impact": 4,
        "score": 16,
        "level": "Critical"
      },
      "new_scores": null,
      "timestamp": "2026-12-16T15:42:04.977203+00:00"
    }
  ]
}
```
