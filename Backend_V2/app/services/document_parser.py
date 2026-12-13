from pathlib import Path

from app.services.pdf_parser import extract_text_from_pdf
from app.services.docx_parser import extract_text_from_docx
from app.services.xlsx_parser import extract_text_from_xlsx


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