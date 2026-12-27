from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

MAX_ROWS_PER_SHEET = 5000


def extract_chunks_from_xlsx(file_path: str) -> tuple[list[dict], int]:
    """One chunk per data row, keeping sheet name, row number, column header and cell reference.
    The first non-empty row of a sheet is treated as its header row."""
    try:
        workbook = load_workbook(filename=file_path, data_only=True, read_only=True)
        chunks = []
        for sheet_number, sheet in enumerate(workbook.worksheets, start=1):
            header: dict[int, str] | None = None
            for row_number, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                if row_number > MAX_ROWS_PER_SHEET:
                    break
                cells = {i: str(v).strip() for i, v in enumerate(row, start=1) if v is not None and str(v).strip()}
                if not cells:
                    continue
                if header is None:
                    header = cells
                    parts = list(cells.values())
                else:
                    parts = [f"{header.get(i, get_column_letter(i))}: {v}" for i, v in cells.items()]
                refs = [f"{get_column_letter(i)}{row_number}" for i in cells]
                chunks.append({"chunk_id": f"s{sheet_number}r{row_number}", "text": " | ".join(parts), "page": None,
                               "section": sheet.title,
                               "location": f"Sheet '{sheet.title}', row {row_number} (cells {', '.join(refs)})"})
        count = len(workbook.worksheets)
        workbook.close()
        return chunks, count
    except Exception as error:
        raise ValueError(f"XLSX text extraction failed: {error}")


def extract_text_from_xlsx(file_path: str):
    """
    Extract text from an Excel workbook.
    """
    lines, current = [], None
    for chunk in extract_chunks_from_xlsx(file_path)[0]:
        if chunk["section"] != current:
            current = chunk["section"]
            lines.append(f"Sheet: {current}")
        lines.append(chunk["text"])
    return "\n".join(lines)
