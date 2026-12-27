from pathlib import Path

from app.services.pdf_parser import extract_chunks_from_pdf, extract_text_from_pdf
from app.services.docx_parser import extract_chunks_from_docx, extract_text_from_docx
from app.services.xlsx_parser import extract_chunks_from_xlsx, extract_text_from_xlsx


def extract_document_text(file_path: str):
    """
    Automatically extract text based on document type.
    """

    extension = Path(file_path).suffix.lower()

    if extension == ".pdf":
        return extract_text_from_pdf(file_path)

    elif extension == ".docx":
        return extract_text_from_docx(file_path)

    elif extension == ".xlsx":
        return extract_text_from_xlsx(file_path)

    else:
        raise ValueError("Unsupported document format")


def extract_document_chunks(file_path: str) -> tuple[list[dict], int | None]:
    """Locatable chunks plus page (PDF) or sheet (XLSX) count."""
    readers = {".pdf": extract_chunks_from_pdf, ".docx": extract_chunks_from_docx, ".xlsx": extract_chunks_from_xlsx}
    reader = readers.get(Path(file_path).suffix.lower())
    if reader is None:
        raise ValueError("Unsupported document format")
    return reader(file_path)
