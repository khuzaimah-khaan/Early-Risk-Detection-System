import re

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

HEADING = re.compile(r"^\d+(\.\d+)*[\.)]?\s+\S.{0,80}$")


def _table_chunks(table: Table, path: str, label: str, section: str | None) -> list[dict]:
    """Rows of a table, including merged cells (once) and nested tables.
    Ported from Backend/llm_prototype/extract_docx_advanced.py."""
    chunks = []
    for row_number, row in enumerate(table.rows, start=1):
        values, nested, seen = [], [], set()
        for column_number, cell in enumerate(row.cells, start=1):
            if cell._tc in seen:          # merged cells repeat the same XML element
                continue
            seen.add(cell._tc)
            if cell.text.strip():
                values.append(cell.text.strip())
            for n, inner in enumerate(cell.tables, start=1):
                nested.append((inner, f"{path}r{row_number}c{column_number}t{n}",
                               f"{label}, row {row_number}, column {column_number}, nested table {n}"))
        if values:
            chunks.append({"chunk_id": f"{path}r{row_number}", "text": " | ".join(values), "page": None,
                           "section": section, "location": f"{label}, row {row_number}"})
        for inner, inner_path, inner_label in nested:
            chunks += _table_chunks(inner, inner_path, inner_label, section)
    return chunks


def extract_chunks_from_docx(file_path: str) -> tuple[list[dict], None]:
    """Paragraphs and table rows in document order.  Word files have no reliable page numbers."""
    try:
        document = Document(file_path)
        chunks, section, paragraph_number, table_number = [], None, 0, 0
        for item in document.iter_inner_content():
            if isinstance(item, Paragraph):
                text = item.text.strip()
                if not text:
                    continue
                paragraph_number += 1
                style = (item.style.name if item.style is not None else "") or ""
                if style.startswith(("Heading", "Title")) or HEADING.match(text):
                    section = text
                chunks.append({"chunk_id": f"para{paragraph_number}", "text": text, "page": None, "section": section,
                               "location": f"Paragraph {paragraph_number}"})
            elif isinstance(item, Table):
                table_number += 1
                chunks += _table_chunks(item, f"t{table_number}", f"Table {table_number}", section)
        return chunks, None
    except Exception as error:
        raise ValueError(f"DOCX text extraction failed: {error}")


def extract_text_from_docx(file_path: str):
    """
    Extract text from a Word document (paragraphs and tables).
    """
    return "\n".join(c["text"] for c in extract_chunks_from_docx(file_path)[0])
