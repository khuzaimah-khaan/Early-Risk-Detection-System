
from docx import Document
from pathlib import Path


input_file = Path("complex_structure_test.docx")

if not input_file.exists():
    print("ERROR: Test DOCX not found.")
    raise SystemExit(1)

document = Document(input_file)

print("\n========== TABLE EVIDENCE EXTRACTION ==========\n")

table_evidence = []

for table_number, table in enumerate(document.tables, start=1):

    headers = [
        cell.text.strip()
        for cell in table.rows[0].cells
    ]

    print(f"TABLE {table_number}")
    print("Headers:", headers)

    for row_number, row in enumerate(
        table.rows[1:], start=1
    ):

        for column_number, cell in enumerate(row.cells):

            column_name = (
                headers[column_number]
                if column_number < len(headers)
                else f"Column {column_number + 1}"
            )

            evidence = {
                "table": table_number,
                "row": row_number,
                "column": column_name,
                "value": cell.text.strip()
            }

            table_evidence.append(evidence)

            print(evidence)

print("\n========== FINAL TABLE EVIDENCE ==========\n")

for item in table_evidence:
    print(item)

output_file = Path("table_evidence_result.json")

import json

output_file.write_text(
    json.dumps(table_evidence, indent=4),
    encoding="utf-8"
)

print("\nSaved:", output_file)
print("\nTotal table cells extracted:", len(table_evidence))
