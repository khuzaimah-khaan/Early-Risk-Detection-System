from sqlalchemy import JSON, Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.sql import func

from app.db.database import Base


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    file_name = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_type = Column(String(20), nullable=False)
    extracted_text = Column(Text, nullable=True)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())
    category = Column(String(100), nullable=True)
    status = Column(String(30), nullable=True)              # PARSED | NO_TEXT | FAILED
    error = Column(Text, nullable=True)
    pages = Column(Integer, nullable=True)
    sha256 = Column(String(64), nullable=True)
    chunks = Column(JSON, nullable=True)                    # [{chunk_id, text, page, section, location}]
    extraction_status = Column(String(30), nullable=True)   # NOT_RUN | COMPLETED | FAILED
    extraction_meta = Column(JSON, nullable=True)           # model, schema version, time, error