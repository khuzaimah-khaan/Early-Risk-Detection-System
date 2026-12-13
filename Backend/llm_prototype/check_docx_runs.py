

from docx import Document
from pathlib import Path


# Check the documents where missing spaces were observed
document_paths = [
    Path(r"D:\fyp files\sample_project.docx"),
    Path(r"D:\fyp files\no_risk_project.docx"),
    Path(r"D:\fyp files\ambiguous_project.docx"),
    Path(r"D:\fyp files\contradictory_project.docx")
]


for file_path in document_paths:

    print("\n" + "=" * 70)
    print("DOCUMENT:", file_path.name)
    print("=" * 70)

    if not file_path.exists():
        print("File not found. Skipping.")
        continue

    document = Document(file_path)

    for paragraph_number, paragraph in enumerate(
        document.paragraphs, start=1
    ):

        if not paragraph.text.strip():
            continue

        print(f"\nParagraph {paragraph_number}")
        print("Combined paragraph text:")
        print(repr(paragraph.text))

        print("Individual Word runs:")

        for run_number, run in enumerate(
            paragraph.runs, start=1
        ):

            print(
                f"  Run {run_number}: {repr(run.text)}"
            )

print("\nDOCX run inspection completed.")
