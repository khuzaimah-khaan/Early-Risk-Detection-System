
from docx import Document
from pathlib import Path


def extract_docx(file_path):

    document = Document(file_path)

    extracted_parts = []

    paragraph_number = 0
    table_number = 0

    # Read paragraphs and tables in document order
    for item in document.iter_inner_content():

        if item.__class__.__name__ == "Paragraph":

            text = item.text.strip()

            if text:
                paragraph_number += 1

                extracted_parts.append(
                    f"[Paragraph {paragraph_number}]\n{text}"
                )

        elif item.__class__.__name__ == "Table":

            table_number += 1

            extracted_parts.append(
                f"[Table {table_number}]"
            )

            for row in item.rows:

                row_text = " | ".join(
                    cell.text.strip()
                    for cell in row.cells
                )

                if row_text.strip():
                    extracted_parts.append(row_text)

    return "\n\n".join(extracted_parts)


if __name__ == "__main__":

    input_file = Path(r"D:\fyp files\sample_project.docx")

    output_file = Path("docx_extracted_text.txt")

    if not input_file.exists():
        print("ERROR: sample_project.docx was not found.")
    else:

        extracted_text = extract_docx(input_file)

        output_file.write_text(
            extracted_text,
            encoding="utf-8"
        )

        print("\n========== DOCX EXTRACTION RESULT ==========\n")

        print(extracted_text)

        print("\n============================================")

        print(f"\nExtraction saved to: {output_file}")
