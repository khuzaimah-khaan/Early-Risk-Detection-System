
import pymupdf
from pathlib import Path


def extract_pdf(file_path):

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"PDF file not found: {file_path}"
        )

    if file_path.suffix.lower() != ".pdf":
        raise ValueError("Only PDF files are supported.")

    document = pymupdf.open(file_path)

    extracted_pages = []

    try:

        for page_number, page in enumerate(
            document, start=1
        ):

            page_text = page.get_text("text")

            page_text = page_text.strip()

            extracted_pages.append(
                f"[Page {page_number}]\n{page_text}"
            )

    finally:
        document.close()

    return "\n\n".join(extracted_pages)


if __name__ == "__main__":

    input_file = Path("sample_project.pdf")

    if not input_file.exists():
        print("ERROR: sample_project.pdf not found.")
        raise SystemExit(1)

    extracted_text = extract_pdf(input_file)

    print("\n========== PDF EXTRACTION RESULT ==========\n")
    print(extracted_text)

    output_file = Path("pdf_extracted_text.txt")

    output_file.write_text(
        extracted_text,
        encoding="utf-8"
    )

    print("\n===========================================")
    print("\nExtraction saved to:", output_file)
