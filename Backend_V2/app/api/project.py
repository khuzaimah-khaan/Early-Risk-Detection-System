from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.core.config import upload_dir
from app.models import AssessmentRun, Document, ExtractedIndicator, MetricSnapshot, RiskAssessment
from app.models.project import Project
from app.schemas.project_schema import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse
)

router = APIRouter(
    prefix="/projects",
    tags=["Projects"]
)


# Create Project
@router.post("/", response_model=ProjectResponse)
def create_project(project: ProjectCreate, db: Session = Depends(get_db)):
    new_project = Project(
        project_name=project.project_name,
        description=project.description
    )

    db.add(new_project)
    db.commit()
    db.refresh(new_project)

    return new_project


# Get All Projects
@router.get("/", response_model=list[ProjectResponse])
def get_projects(db: Session = Depends(get_db)):
    return db.query(Project).all()


# Get Project by ID
@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()

    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    return project


# Update Project
@router.put("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: int,
    project: ProjectUpdate,
    db: Session = Depends(get_db)
):
    existing_project = db.query(Project).filter(
        Project.id == project_id
    ).first()

    if existing_project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    update_data = project.model_dump(exclude_unset=True)

    for key, value in update_data.items():
        setattr(existing_project, key, value)

    db.commit()
    db.refresh(existing_project)

    return existing_project


# Delete Project
@router.delete("/{project_id}")
def delete_project(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()

    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    # Assessment history and manual risks are audit records: refuse rather than destroy them.
    if (db.query(AssessmentRun).filter(AssessmentRun.project_id == project_id).count()
            or db.query(RiskAssessment).filter(RiskAssessment.project_id == project_id).count()):
        raise HTTPException(status_code=409, detail="This project has risk records and cannot be deleted")

    files = [Path(d.file_path) for d in db.query(Document).filter(Document.project_id == project_id)]
    db.query(ExtractedIndicator).filter(ExtractedIndicator.project_id == project_id).delete()
    db.query(MetricSnapshot).filter(MetricSnapshot.project_id == project_id).delete()
    db.query(Document).filter(Document.project_id == project_id).delete()
    db.delete(project)
    db.commit()
    for path in files:
        if path.resolve().is_relative_to(upload_dir().resolve()):
            path.unlink(missing_ok=True)

    return {
        "message": "Project deleted successfully"
    }