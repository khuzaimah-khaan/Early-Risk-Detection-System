from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class RiskAssessmentCreate(BaseModel):
    risk_title: str
    risk_description: Optional[str] = None
    likelihood: int = Field(ge=1, le=5)
    impact: int = Field(ge=1, le=5)
    mitigation: Optional[str] = None


class RiskAssessmentUpdate(BaseModel):
    risk_title: Optional[str] = None
    risk_description: Optional[str] = None
    likelihood: Optional[int] = Field(default=None, ge=1, le=5)
    impact: Optional[int] = Field(default=None, ge=1, le=5)
    mitigation: Optional[str] = None
    status: Optional[str] = None


class RiskAssessmentResponse(BaseModel):
    id: int
    project_id: int
    risk_title: str
    risk_description: Optional[str] = None
    likelihood: Optional[int] = None
    impact: Optional[int] = None
    risk_score: Optional[int] = None
    risk_level: Optional[str] = None
    mitigation: Optional[str] = None
    status: str
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True