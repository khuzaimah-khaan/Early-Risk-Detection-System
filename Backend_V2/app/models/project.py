from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.sql import func

from app.db.database import Base


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    project_name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(50), default="Active")
    domain = Column(String(100), nullable=True)
    methodology = Column(String(50), nullable=True)
    phase = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())