"""Merge stored metric snapshots: the newest supplied value of each metric wins and keeps its source."""
from sqlalchemy.orm import Session

from app.models.assessment import MetricSnapshot


def snapshots(db: Session, project_id: int) -> list[MetricSnapshot]:
    return db.query(MetricSnapshot).filter(MetricSnapshot.project_id == project_id).order_by(MetricSnapshot.id).all()


def current_metrics(db: Session, project_id: int) -> tuple[dict, dict]:
    metrics, context = {}, {}
    for snap in snapshots(db, project_id):
        for name, value in (snap.values or {}).items():
            metrics[name] = {"value": value, "source": snap.source_name, "measured_at": snap.measured_at,
                             "snapshot_id": snap.id}
        context.update(snap.context or {})
    return metrics, context
