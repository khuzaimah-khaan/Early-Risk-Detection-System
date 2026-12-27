import pymupdf


def extract_text_from_pdf(file_path: str):
    """
    Extract text from a PDF file.
    """

    try:
        document = pymupdf.open(file_path)

        extracted_pages = []

        for page_number, page in enumerate(document, start=1):
            page_text = page.get_text()

            extracted_pages.append({
                "page_number": page_number,
                "text": page_text
            })

        document.close()

        return extracted_pages

    except Exception as error:
        raise ValueError(f"PDF text extraction failed: {error}")


def extract_chunks_from_pdf(file_path: str) -> tuple[list[dict], int]:
    """One chunk per non-empty page, so evidence can be traced to a page number."""
    pages = extract_text_from_pdf(file_path)
    chunks = [{"chunk_id": f"p{p['page_number']}", "text": p["text"].strip(), "page": p["page_number"],
               "section": None, "location": f"Page {p['page_number']}"}
              for p in pages if p["text"].strip()]
    return chunks, len(pages)
