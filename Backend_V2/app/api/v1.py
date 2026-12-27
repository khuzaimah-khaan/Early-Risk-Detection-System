"""The /api/v1 routes used by the React frontend. Handlers validate, persist and delegate;
matching and scoring live only in the risk_engine package."""
import json
from datetime import date, datetime, timezone
from typing import Optional

from app.services.jira_client import fetch_jira_csv, JiraConnectionError
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from risk_engine import METRIC_FIELDS, AssessmentInputError, apply_reviewer_scores
from risk_engine.schemas import check_metric
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.core import config
from app.db.database import get_db
from app.models.assessment import AssessmentRun, ExtractedIndicator, MetricSnapshot, ReviewEvent, RiskFinding
from app.models.document import Document
from app.models.project import Project
from app.services import assessment_service as service
from app.services.extraction import ExtractionError, get_extractor
from app.services.metrics_import import ImportFailure, parse_project_file
from app.services.metrics_store import current_metrics, snapshots
from app.services.storage import read_limited, safe_name, store_document

router = APIRouter(prefix="/api/v1")

REVIEW_LABELS = {
    "PENDING_REVIEW": "Pending review",
    "CONFIRMED": "Confirmed",
    "REJECTED": "Rejected",
    "NEEDS_MORE_INFORMATION": "Needs more information",
}

REVIEW_INPUTS = {
    "confirmed": "CONFIRMED",
    "rejected": "REJECTED",
    "needs_more_information": "NEEDS_MORE_INFORMATION",
    "more information requested": "NEEDS_MORE_INFORMATION",
    "pending_review": "PENDING_REVIEW",
}

CONTEXT_FIELDS = (
    "requirements_count",
    "planned_duration_months",
    "budget_estimate",
    "technology_stack",
    "external_dependencies",
    "project_notes",
    "project_start",
    "planned_completion",
)


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


def _row(db: Session, model, ident: str, label: str):
    row = db.get(model, int(ident)) if ident.isdigit() and int(ident) < 2**31 else None
    if row is None:
        raise HTTPException(404, f"{label} not found")
    return row


# ---------------------------------------------------------------- health, projects, dashboard

@router.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(503, "Database is not reachable")
    return {
        "status": "healthy",
        "database": "connected",
        "gemini_configured": config.gemini_api_key() is not None,
    }


class ProjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=5000)
    domain: Optional[str] = Field(default=None, max_length=100)
    methodology: Optional[str] = Field(default=None, max_length=50)
    phase: Optional[str] = Field(default=None, max_length=50)


class ProjectPatch(ProjectIn):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    status: Optional[str] = Field(default=None, max_length=50)


def project_out(p: Project) -> dict:
    return {
        "id": str(p.id),
        "name": p.project_name,
        "description": p.description,
        "domain": p.domain,
        "methodology": p.methodology,
        "phase": p.phase,
        "status": p.status,
        "created_at": _iso(p.created_at),
    }


@router.get("/projects")
def list_projects(db: Session = Depends(get_db)):
    return [project_out(p) for p in db.query(Project).order_by(Project.id.desc()).all()]


@router.post("/projects", status_code=201)
def create_project(body: ProjectIn, db: Session = Depends(get_db)):
    project = Project(
        project_name=body.name,
        description=body.description or None,
        domain=body.domain or None,
        methodology=body.methodology,
        phase=body.phase or None,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project_out(project)


@router.get("/projects/{project_id}")
def get_project(project_id: str, db: Session = Depends(get_db)):
    return project_out(_row(db, Project, project_id, "Project"))


@router.put("/projects/{project_id}")
def update_project(project_id: str, body: ProjectPatch, db: Session = Depends(get_db)):
    project = _row(db, Project, project_id, "Project")
    data = body.model_dump(exclude_unset=True)

    if "name" in data:
        if not data["name"]:
            raise HTTPException(422, "name cannot be empty")
        project.project_name = data.pop("name")

    for key, value in data.items():
        setattr(project, key, value)

    db.commit()
    return project_out(project)


def _latest_run(db: Session, project_id: int, finished: bool = False) -> Optional[AssessmentRun]:
    query = db.query(AssessmentRun).filter(AssessmentRun.project_id == project_id)

    if finished:
        query = query.filter(AssessmentRun.status.in_(("COMPLETED", "REQUIRES_REVIEW")))

    return query.order_by(AssessmentRun.id.desc()).first()


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    projects = db.query(Project).all()
    runs = [r for p in projects if (r := _latest_run(db, p.id, finished=True))]

    findings = (
        db.query(RiskFinding)
        .filter(RiskFinding.assessment_id.in_([r.id for r in runs]))
        .all()
        if runs else []
    )

    levels = {level: 0 for level in ("Critical", "High", "Medium", "Low", "Not assessed")}

    for finding in findings:
        levels[finding.payload["level"]] += 1

    total = db.query(ExtractedIndicator).count()
    valid = db.query(ExtractedIndicator).filter(
        ExtractedIndicator.evidence_status == "VALIDATED"
    ).count()

    return {
        "projects": len(projects),
        "assessed_projects": len(runs),
        "latest_findings": len(findings),
        "awaiting_review": sum(f.review_status == "PENDING_REVIEW" for f in findings),
        "by_level": levels,
        "statements_extracted": total,
        "statements_validated": valid,
        "evidence_validity_pct": round(100 * valid / total, 1) if total else None,
    }


# ---------------------------------------------------------------- documents

def document_out(db: Session, d: Document) -> dict:
    counts = {"VALIDATED": 0, "REJECTED": 0}

    for (status,) in db.query(ExtractedIndicator.evidence_status).filter(
        ExtractedIndicator.document_id == d.id
    ):
        counts[status] += 1

    return {
        "id": str(d.id),
        "project_id": str(d.project_id),
        "file_name": d.file_name,
        "file_type": d.file_type,
        "category": d.category,
        "status": d.status or "Uploaded",
        "uploaded_at": _iso(d.uploaded_at),
        "pages": d.pages if d.file_type == ".pdf" else None,
        "sheets": d.pages if d.file_type == ".xlsx" else None,
        "error": d.error,
        "extraction_status": d.extraction_status or "NOT_RUN",
        "extraction_error": (d.extraction_meta or {}).get("error"),
        "indicators_validated": counts["VALIDATED"],
        "indicators_rejected": counts["REJECTED"],
    }


@router.get("/projects/{project_id}/documents")
def list_documents(project_id: str, db: Session = Depends(get_db)):
    project = _row(db, Project, project_id, "Project")
    return [
        document_out(db, d)
        for d in db.query(Document)
        .filter(Document.project_id == project.id)
        .order_by(Document.id)
    ]


@router.post("/projects/{project_id}/documents", status_code=201)
def upload_documents(
    project_id: str,
    files: list[UploadFile] = File(...),
    category: str = Form(""),
    db: Session = Depends(get_db),
):
    project = _row(db, Project, project_id, "Project")

    if len(files) > 20:
        raise HTTPException(400, "Upload at most 20 files at a time.")

    items, errors, codes = [], [], []

    for file in files:
        try:
            items.append(
                document_out(db, store_document(db, project.id, file, category[:100] or None))
            )
        except HTTPException as error:
            codes.append(error.status_code)
            errors.append({"file_name": file.filename, "detail": error.detail})
        finally:
            file.file.close()

    if not items:
        raise HTTPException(
            codes[0],
            "; ".join(f"{e['file_name']}: {e['detail']}" for e in errors),
        )

    return {"items": items, "errors": errors}


@router.get("/documents/{document_id}")
def get_document(document_id: str, db: Session = Depends(get_db)):
    document = _row(db, Document, document_id, "Document")
    return {**document_out(db, document), "chunks": document.chunks or []}


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, db: Session = Depends(get_db)):
    from pathlib import Path

    document = _row(db, Document, document_id, "Document")
    path = Path(document.file_path)

    db.query(ExtractedIndicator).filter(
        ExtractedIndicator.document_id == document.id
    ).delete()

    db.delete(document)
    db.commit()

    if path.resolve().is_relative_to(config.upload_dir().resolve()):
        path.unlink(missing_ok=True)

    return {
        "message": "Document deleted. Earlier assessments keep their copy of the evidence."
    }


@router.get("/documents/{document_id}/indicators")
def get_indicators(document_id: str, db: Session = Depends(get_db)):
    document = _row(db, Document, document_id, "Document")

    return {
        "document_id": str(document.id),
        "extraction_status": document.extraction_status or "NOT_RUN",
        "extraction": document.extraction_meta,
        "indicators": service.stored_indicators(db, document.id),
    }


@router.post("/documents/{document_id}/extract")
def extract_document(
    document_id: str,
    db: Session = Depends(get_db),
    extractor=Depends(get_extractor),
):
    document = _row(db, Document, document_id, "Document")

    if extractor is None:
        raise HTTPException(
            503,
            "Gemini is not configured. Set GEMINI_API_KEY in Backend_V2/.env and restart.",
        )

    if not document.chunks:
        raise HTTPException(422, "This document has no parsed text to analyse.")

    try:
        service.run_extraction(db, document, extractor)
    except ExtractionError as error:
        raise HTTPException(502, str(error))

    return get_indicators(document_id, db)


# ---------------------------------------------------------------- metrics

def metrics_out(db: Session, project_id: int) -> dict:
    metrics, context = current_metrics(db, project_id)

    return {
        "metrics": {
            n: {**m, "label": METRIC_FIELDS[n][0]}
            for n, m in metrics.items()
        },
        "context": context,
        "fields": [
            {
                "name": n,
                "label": label,
                "kind": kind,
                "value": metrics.get(n, {}).get("value"),
            }
            for n, (label, kind) in METRIC_FIELDS.items()
        ],
        "snapshots": [
            {
                "id": str(s.id),
                "source_type": s.source_type,
                "source_name": s.source_name,
                "measured_at": s.measured_at,
                "values": s.values,
                "import_meta": s.import_meta,
            }
            for s in reversed(snapshots(db, project_id))
        ],
    }


@router.get("/projects/{project_id}/metrics")
def get_metrics(project_id: str, db: Session = Depends(get_db)):
    return metrics_out(db, _row(db, Project, project_id, "Project").id)


@router.post("/projects/{project_id}/metrics", status_code=201)
def save_metrics(project_id: str, body: dict, db: Session = Depends(get_db)):
    project = _row(db, Project, project_id, "Project")
    values, context, errors = {}, {}, []

    for key, value in body.items():
        if value is None or value == "":
            continue

        name = "requirement_changes" if key == "requirements_changes" else key

        if name in METRIC_FIELDS:
            try:
                values[name] = check_metric(name, value)
            except AssessmentInputError as error:
                errors.append(str(error))

        elif name in CONTEXT_FIELDS and isinstance(value, (str, int, float)):
            context[name] = value[:5000] if isinstance(value, str) else value

        else:
            errors.append(f"Unknown field '{key}'.")

    if errors:
        raise HTTPException(422, " ".join(errors))

    if not values and not context:
        raise HTTPException(422, "Enter at least one value.")

    db.add(
        MetricSnapshot(
            project_id=project.id,
            values=values,
            context=context,
            source_type="manual",
            source_name="Manual entry",
            measured_at=datetime.now(timezone.utc).isoformat(),
        )
    )

    db.commit()
    return metrics_out(db, project.id)


@router.delete("/projects/{project_id}/metrics/{snapshot_id}")
def delete_snapshot(project_id: str, snapshot_id: str, db: Session = Depends(get_db)):
    project = _row(db, Project, project_id, "Project")
    snapshot = _row(db, MetricSnapshot, snapshot_id, "Metric snapshot")

    if snapshot.project_id != project.id:
        raise HTTPException(404, "Metric snapshot not found")

    db.delete(snapshot)
    db.commit()

    return metrics_out(db, project.id)


def _parse_import(
    file: UploadFile,
    as_of: str,
    date_order: str,
    mapping: str,
) -> tuple[str, dict]:
    name = safe_name(file.filename)

    try:
        when = date.fromisoformat(as_of) if as_of else date.today()
        chosen = json.loads(mapping) if mapping else None

        if chosen is not None and not (
            isinstance(chosen, dict)
            and all(isinstance(v, str) for v in chosen.values())
        ):
            raise ValueError

    except (ValueError, RecursionError):
        raise HTTPException(
            422,
            "as_of must be YYYY-MM-DD and mapping a JSON object of field to column name.",
        )

    if date_order not in ("dmy", "mdy"):
        raise HTTPException(422, "date_order must be dmy or mdy.")

    try:
        return name, parse_project_file(
            name,
            read_limited(file),
            as_of=when,
            date_order=date_order,
            mapping=chosen,
        )
    except ImportFailure as error:
        raise HTTPException(422, str(error))


@router.post("/projects/{project_id}/metrics/import/preview")
def preview_import(
    project_id: str,
    file: UploadFile = File(...),
    as_of: str = Form(""),
    date_order: str = Form("dmy"),
    mapping: str = Form(""),
    db: Session = Depends(get_db),
):
    _row(db, Project, project_id, "Project")
    return _parse_import(file, as_of, date_order, mapping)[1]


@router.post("/projects/{project_id}/metrics/import", status_code=201)
def commit_import(
    project_id: str,
    file: UploadFile = File(...),
    as_of: str = Form(""),
    date_order: str = Form("dmy"),
    mapping: str = Form(""),
    db: Session = Depends(get_db),
):
    project = _row(db, Project, project_id, "Project")
    name, result = _parse_import(file, as_of, date_order, mapping)

    meta = {
        k: result[k]
        for k in (
            "format",
            "kind",
            "mapping",
            "as_of",
            "records_read",
            "records_used",
            "duplicates",
            "error_count",
            "warnings",
            "unavailable",
        )
    }

    db.add(
        MetricSnapshot(
            project_id=project.id,
            values=result["metrics"],
            context=result["context"],
            source_type="import",
            source_name=name,
            measured_at=result["as_of"],
            import_meta=meta,
        )
    )

    db.commit()

    return {"imported": result["metrics"], **metrics_out(db, project.id)}


# ---------------------------------------------------------------- Jira integration
@router.post("/projects/{project_id}/metrics/jira", status_code=201)
def import_jira_metrics(
    project_id: str,
    jira_url: str = Form(...),
    db: Session = Depends(get_db),
):
    project = _row(db, Project, project_id, "Project")

    try:
        project_key, csv_data = fetch_jira_csv(jira_url)

        result = parse_project_file(
            "jira_export.csv",
            csv_data,
            as_of=date.today(),
        )

    except JiraConnectionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    except ImportFailure as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    meta = {
        k: result[k]
        for k in (
            "format",
            "kind",
            "mapping",
            "as_of",
            "records_read",
            "records_used",
            "duplicates",
            "error_count",
            "warnings",
            "unavailable",
        )
    }

    snapshot = MetricSnapshot(
        project_id=project.id,
        values=result["metrics"],
        context=result["context"],
        source_type="import",
        source_name=f"Jira project {project_key}",
        measured_at=result["as_of"],
        import_meta=meta,
    )

    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)

    return {
        "message": "Jira metrics imported successfully.",
        "jira_project_key": project_key,
        "records_read": result["records_read"],
        "records_used": result["records_used"],
        "duplicates": result["duplicates"],
        "error_count": result["error_count"],
        "warnings": result["warnings"],
        "snapshot_id": snapshot.id,
        "imported": result["metrics"],
        **metrics_out(db, project.id),
    }