import os
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.document import Document
from app.models.project import Project
from app.services.document_parser import extract_document_text


router = APIRouter(
    prefix="/documents",
    tags=["Documents"]
)

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx"}


# Upload Document
@router.post("/upload/{project_id}")
def upload_document(
    project_id: int,
    file: UploadFile = File(...),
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

    file_extension = Path(file.filename).suffix.lower()

    if file_extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, DOCX and XLSX files are allowed"
        )

    file_path = UPLOAD_DIR / file.filename

    if file_path.exists():
        raise HTTPException(
            status_code=409,
            detail="A file with this name already exists"
        )

    try:
        with file_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        extracted_text = extract_document_text(str(file_path))

        if isinstance(extracted_text, list):
            extracted_text = "\n\n".join(
                f"Page {page['page_number']}:\n{page['text']}"
                for page in extracted_text
            )

        new_document = Document(
            project_id=project_id,
            file_name=file.filename,
            file_path=str(file_path),
            file_type=file_extension,
            extracted_text=extracted_text
        )

        db.add(new_document)
        db.commit()
        db.refresh(new_document)

        return {
            "message": "Document uploaded successfully",
            "document_id": new_document.id,
            "project_id": project_id,
            "file_name": new_document.file_name,
            "file_type": new_document.file_type
        }

    except Exception:
        db.rollback()

        if file_path.exists():
            os.remove(file_path)

        raise HTTPException(
            status_code=500,
            detail="Document upload failed"
        )

    finally:
        file.file.close()


# Get All Documents of a Project
@router.get("/project/{project_id}")
def get_project_documents(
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

    documents = db.query(Document).filter(
        Document.project_id == project_id
    ).all()

    return documents


# Get Document by ID
@router.get("/{document_id}")
def get_document(
    document_id: int,
    db: Session = Depends(get_db)
):
    document = db.query(Document).filter(
        Document.id == document_id
    ).first()

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    return document