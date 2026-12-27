"""Assessment orchestration: gather inputs, call the risk engine, persist.  No scoring happens here."""
import logging
from datetime import datetime, timezone

from risk_engine import SCHEMA_VERSION, assess
from sqlalchemy.orm import Session

from app.models.assessment import AssessmentRun, ExtractedIndicator, RiskFinding
from app.models.document import Document
from app.models.project import Project
from app.services.extraction import (EXTRACTION_SCHEMA_VERSION, ExtractionError, GeminiExtractor,
                                     extract_and_validate, extraction_meta)
from app.services.metrics_store import current_metrics

logger = logging.getLogger("erd.assessment")


def stored_indicators(db: Session, document_id: int) -> list[dict]:
    rows = db.query(ExtractedIndicator).filter(ExtractedIndicator.document_id == document_id).order_by(ExtractedIndicator.id).all()
    return [r.payload for r in rows]


def run_extraction(db: Session, document: Document, extractor: GeminiExtractor) -> list[dict]:
    """Extract and validate one document and keep the result.  Raises ExtractionError."""
    try:
        items = extract_and_validate(extractor, str(document.id), document.chunks or [])
    except ExtractionError as error:
        document.extraction_status = "FAILED"
        document.extraction_meta = extraction_meta(extractor.model, str(error))
        db.commit()
        raise
    db.query(ExtractedIndicator).filter(ExtractedIndicator.document_id == document.id).delete()
    for item in items:
        item["document_name"] = document.file_name
        db.add(ExtractedIndicator(project_id=document.project_id, document_id=document.id, payload=item,
                                  evidence_status=item["evidence_status"]))
    document.extraction_status = "COMPLETED"
    document.extraction_meta = extraction_meta(extractor.model)
    db.commit()
    return items


def build_input(db: Session, project: Project, run_id: int, extractor: GeminiExtractor | None) -> tuple[dict, list[str], list[dict]]:
    """The shared assessment input, processing notes and the list of documents looked at."""
    notes, documents, indicators = [], [], []
    for doc in db.query(Document).filter(Document.project_id == project.id).order_by(Document.id).all():
        entry = {"document_id": str(doc.id), "file_name": doc.file_name, "indicators": 0, "rejected": 0}
        documents.append(entry)
        if doc.status != "PARSED" or not doc.chunks:
            entry["outcome"] = "not analysed: no parsed text"
            notes.append(f"{doc.file_name}: no parsed text, so it was not analysed.")
            continue
        current = (doc.extraction_status == "COMPLETED"
                   and (doc.extraction_meta or {}).get("schema_version") == EXTRACTION_SCHEMA_VERSION)
        if current:
            items = stored_indicators(db, doc.id)
        elif extractor is None:
            entry["outcome"] = "not analysed: Gemini is not configured"
            notes.append(f"{doc.file_name}: not analysed because GEMINI_API_KEY is not configured.")
            continue
        else:
            try:
                items = run_extraction(db, doc, extractor)
            except ExtractionError as error:
                entry["outcome"] = "extraction failed"
                notes.append(f"{doc.file_name}: {error}")
                continue
        entry.update(outcome="analysed", indicators=len(items),
                     rejected=sum(i["evidence_status"] != "VALIDATED" for i in items))
        indicators += items
    metrics, context = current_metrics(db, project.id)
    context.update({k: v for k, v in (("methodology", project.methodology), ("phase", project.phase),
                                      ("domain", project.domain)) if v})
    data = {"schema_version": SCHEMA_VERSION, "project_id": str(project.id), "assessment_id": str(run_id),
            "project_context": context, "project_metrics": metrics, "document_indicators": indicators}
    return data, notes, documents


def execute_assessment(session_factory, run_id: int, extractor: GeminiExtractor | None) -> None:
    db: Session = session_factory()
    try:
        run = db.get(AssessmentRun, run_id)
        run.status = "PROCESSING"
        db.commit()
        project = db.get(Project, run.project_id)
        data, notes, documents = build_input(db, project, run.id, extractor)
        run.input_snapshot = data
        analysed = any(d.get("outcome") == "analysed" for d in documents)
        if not analysed and not data["project_metrics"]:
            run.status = "FAILED"
            run.error = "Nothing could be assessed. " + " ".join(notes)
        else:
            result = assess(data)
            findings = result.pop("findings")
            result["processing_notes"] = notes
            result["documents"] = documents
            for finding in findings:
                db.add(RiskFinding(assessment_id=run.id, project_id=run.project_id, risk_code=finding["risk_id"],
                                   payload=finding))
            run.result = result
            run.versions = {"input_schema": SCHEMA_VERSION, "extraction_schema": EXTRACTION_SCHEMA_VERSION,
                            "engine": result["engine_version"], "knowledge_base": result["kb_version"],
                            "scoring_rules": result["scoring_rule_version"], "operational_rules": result["rules_version"],
                            "model": extractor.model if extractor else None}
            needs_review = (notes or any(f["assessment_status"] != "assessed" for f in findings)
                            or any(d.get("rejected") for d in documents) or result["excluded_indicators"])
            run.status = "REQUIRES_REVIEW" if needs_review else "COMPLETED"
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
    except Exception:
        logger.exception("Assessment %s failed", run_id)
        db.rollback()
        run = db.get(AssessmentRun, run_id)
        run.status, run.error = "FAILED", "The assessment failed. See the server log."
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()
