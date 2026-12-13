from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.sql import func

from app.db.database import Base


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)

    risk_title = Column(String(255), nullable=False)
    risk_description = Column(Text, nullable=True)

    likelihood = Column(Integer, nullable=True)
    impact = Column(Integer, nullable=True)
    risk_score = Column(Integer, nullable=True)

    risk_level = Column(String(50), nullable=True)
    mitigation = Column(Text, nullable=True)
    status = Column(String(50), default="Pending")

    created_at = Column(DateTime(timezone=True), server_default=func.now())