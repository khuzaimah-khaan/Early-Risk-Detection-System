from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.project import Project
from app.models.risk_assessment import RiskAssessment
from app.schemas.risk_schema import (
    RiskAssessmentCreate,
    RiskAssessmentUpdate,
    RiskAssessmentResponse
)


router = APIRouter(
    prefix="/risks",
    tags=["Risk Assessments"]
)


def calculate_risk_level(score):
    if score <= 4:
        return "Low"
    elif score <= 9:
        return "Medium"
    elif score <= 15:
        return "High"
    else:
        return "Critical"


# Create Risk Assessment
@router.post(
    "/project/{project_id}",
    response_model=RiskAssessmentResponse
)
def create_risk_assessment(
    project_id: int,
    risk: RiskAssessmentCreate,
    db: Session = Depends(get_db)
):
    project = db.query(Project).filter(
        Project.id == project_id
    ).first()

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    risk_score = risk.likelihood * risk.impact
    risk_level = calculate_risk_level(risk_score)

    new_risk = RiskAssessment(
        project_id=project_id,
        risk_title=risk.risk_title,
        risk_description=risk.risk_description,
        likelihood=risk.likelihood,
        impact=risk.impact,
        risk_score=risk_score,
        risk_level=risk_level,
        mitigation=risk.mitigation
    )

    db.add(new_risk)
    db.commit()
    db.refresh(new_risk)

    return new_risk


# Get All Risks of a Project
@router.get(
    "/project/{project_id}",
    response_model=list[RiskAssessmentResponse]
)
def get_project_risks(
    project_id: int,
    db: Session = Depends(get_db)
):
    project = db.query(Project).filter(
        Project.id == project_id
    ).first()

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    return db.query(RiskAssessment).filter(
        RiskAssessment.project_id == project_id
    ).all()


# Get Risk by ID
@router.get(
    "/{risk_id}",
    response_model=RiskAssessmentResponse
)
def get_risk(
    risk_id: int,
    db: Session = Depends(get_db)
):
    risk = db.query(RiskAssessment).filter(
        RiskAssessment.id == risk_id
    ).first()

    if risk is None:
        raise HTTPException(
            status_code=404,
            detail="Risk assessment not found"
        )

    return risk


# Update Risk Assessment
@router.put(
    "/{risk_id}",
    response_model=RiskAssessmentResponse
)
def update_risk(
    risk_id: int,
    risk_data: RiskAssessmentUpdate,
    db: Session = Depends(get_db)
):
    existing_risk = db.query(RiskAssessment).filter(
        RiskAssessment.id == risk_id
    ).first()

    if existing_risk is None:
        raise HTTPException(
            status_code=404,
            detail="Risk assessment not found"
        )

    update_data = risk_data.model_dump(exclude_unset=True)

    for key, value in update_data.items():
        setattr(existing_risk, key, value)

    if (
        existing_risk.likelihood is not None
        and existing_risk.impact is not None
    ):
        existing_risk.risk_score = (
            existing_risk.likelihood * existing_risk.impact
        )
        existing_risk.risk_level = calculate_risk_level(
            existing_risk.risk_score
        )

    db.commit()
    db.refresh(existing_risk)

    return existing_risk


# Delete Risk Assessment
@router.delete("/{risk_id}")
def delete_risk(
    risk_id: int,
    db: Session = Depends(get_db)
):
    risk = db.query(RiskAssessment).filter(
        RiskAssessment.id == risk_id
    ).first()

    if risk is None:
        raise HTTPException(
            status_code=404,
            detail="Risk assessment not found"
        )

    db.delete(risk)
    db.commit()

    return {
        "message": "Risk assessment deleted successfully"
    }