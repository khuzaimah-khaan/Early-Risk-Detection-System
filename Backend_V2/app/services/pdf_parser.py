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