"""Safe storage of an uploaded document and creation of its database row."""
import hashlib
import re
import uuid
import zipfile
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core import config
from app.models.document import Document
from app.services.document_parser import extract_document_chunks

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx"}
MAX_UNZIPPED_BYTES = 150 * 1024 * 1024


def safe_name(filename: str | None) -> str:
    """Base name only, without path parts or control characters."""
    name = (filename or "").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^\w\-. ()]", "_", name).strip(" .")
    if not name:
        raise HTTPException(400, "The file has no usable name.")
    stem, suffix = Path(name).stem[:120], Path(name).suffix
    return stem + suffix


def read_limited(file: UploadFile) -> bytes:
    limit = config.max_upload_bytes()
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File is larger than the {limit // (1024 * 1024)} MB limit.")
    if not data:
        raise HTTPException(400, "The file is empty.")
    return data


def check_content(name: str, data: bytes) -> None:
    """The content must match the extension; Office files must not be decompression bombs."""
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, "Only PDF, DOCX and XLSX files are allowed")
    if suffix == ".pdf":
        if b"%PDF" not in data[:1024]:
            raise HTTPException(400, "The file is not a valid PDF.")
        return
    import io
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED_BYTES:
                raise HTTPException(413, "The file expands to more data than is allowed.")
            required = "word/document.xml" if suffix == ".docx" else "xl/workbook.xml"
            if required not in z.namelist():
                raise HTTPException(400, f"The file is not a valid {suffix[1:].upper()} document.")
    except zipfile.BadZipFile:
        raise HTTPException(400, f"The file is not a valid {suffix[1:].upper()} document.")


def store_document(db: Session, project_id: int, file: UploadFile, category: str | None = None) -> Document:
    name = safe_name(file.filename)
    data = read_limited(file)
    check_content(name, data)
    digest = hashlib.sha256(data).hexdigest()
    same = db.query(Document).filter(Document.project_id == project_id,
                                     (Document.file_name == name) | (Document.sha256 == digest)).first()
    if same is not None:
        raise HTTPException(409, f"This file (or one with the same name) is already uploaded as '{same.file_name}'.")

    folder = config.upload_dir() / str(project_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}_{name}"
    path.write_bytes(data)
    try:
        chunks, pages = extract_document_chunks(str(path))
    except Exception:
        path.unlink(missing_ok=True)
        raise HTTPException(400, "The document could not be read. It may be damaged or password protected.")

    text = "\n\n".join(f"{c['location']}:\n{c['text']}" for c in chunks)
    document = Document(project_id=project_id, file_name=name, file_path=str(path), file_type=path.suffix.lower(),
                        extracted_text=text, category=category, sha256=digest, chunks=chunks, pages=pages,
                        status="PARSED" if chunks else "NO_TEXT", extraction_status="NOT_RUN",
                        error=None if chunks else "No readable text (a scanned PDF needs OCR, which is not included).")
    try:
        db.add(document)
        db.commit()
        db.refresh(document)
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)
        raise
    return document
