"""Persistence for metrics, extracted indicators, assessment runs, findings and reviews.

Runs are append-only: a new assessment never overwrites an earlier one, and every review
action adds a row to ``review_events``.
"""
from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.sql import func

from app.db.database import Base


def _created():
    return Column(DateTime(timezone=True), server_default=func.now())


class MetricSnapshot(Base):
    __tablename__ = "metric_snapshots"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    values = Column(JSON, nullable=False)             # only the metrics that were actually supplied
    context = Column(JSON, nullable=True)             # free-text context, preserved but not scored
    source_type = Column(String(20), nullable=False)  # manual | import
    source_name = Column(String(255), nullable=False)
    measured_at = Column(String(40), nullable=False)
    import_meta = Column(JSON, nullable=True)
    created_at = _created()


class ExtractedIndicator(Base):
    """Latest extraction of one document.  Runs keep their own copy in ``input_snapshot``."""
    __tablename__ = "extracted_indicators"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False, index=True)
    payload = Column(JSON, nullable=False)
    evidence_status = Column(String(20), nullable=False)   # VALIDATED | REJECTED
    created_at = _created()


class AssessmentRun(Base):
    __tablename__ = "assessment_runs"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="PENDING")
    input_snapshot = Column(JSON, nullable=True)
    result = Column(JSON, nullable=True)
    versions = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    created_at = _created()
    completed_at = Column(DateTime(timezone=True), nullable=True)


class RiskFinding(Base):
    __tablename__ = "risk_findings"

    id = Column(Integer, primary_key=True)
    assessment_id = Column(Integer, ForeignKey("assessment_runs.id"), nullable=False, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    risk_code = Column(String(20), nullable=False)
    payload = Column(JSON, nullable=False)
    review_status = Column(String(30), nullable=False, default="PENDING_REVIEW")
    created_at = _created()


class ReviewEvent(Base):
    __tablename__ = "review_events"

    id = Column(Integer, primary_key=True)
    finding_id = Column(Integer, ForeignKey("risk_findings.id"), nullable=False, index=True)
    decision = Column(String(30), nullable=False)
    note = Column(Text, nullable=True)
    previous_status = Column(String(30), nullable=False)
    new_status = Column(String(30), nullable=False)
    previous_scores = Column(JSON, nullable=True)
    new_scores = Column(JSON, nullable=True)
    created_at = _created()
