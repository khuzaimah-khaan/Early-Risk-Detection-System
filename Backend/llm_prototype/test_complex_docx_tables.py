
from docx import Document
from pathlib import Path

from extract_docx import extract_docx


# Create a complex DOCX document
test_file = Path("nested_merged_tables_test.docx")

document = Document()

document.add_heading(
    "Software Project Risk Report", level=1
)

document.add_paragraph(
    "The project has several outstanding risks."
)

# Main table
main_table = document.add_table(rows=2, cols=3)
main_table.style = "Table Grid"

# Headers
main_table.rows[0].cells[0].text = "Risk"
main_table.rows[0].cells[1].text = "Owner"
main_table.rows[0].cells[2].text = "Status"

# Merge cells in the second row
merged_cell = main_table.rows[1].cells[0].merge(
    main_table.rows[1].cells[1]
)

merged_cell.text = "Database Integration Delay"

main_table.rows[1].cells[2].text = "High"

# Add a nested table inside the merged cell
nested_table = merged_cell.add_table(
    rows=2,
    cols=2
)

nested_table.style = "Table Grid"

nested_table.rows[0].cells[0].text = "Cause"
nested_table.rows[0].cells[1].text = "Details"

nested_table.rows[1].cells[0].text = "Technical"
nested_table.rows[1].cells[1].text = (
    "Unresolved database connection issues"
)

document.add_paragraph(
    "The project manager must review the delay."
)

document.save(test_file)

print("Complex DOCX created:", test_file)


# Inspect document structure
loaded_document = Document(test_file)

print("\n========== DOCUMENT STRUCTURE ==========\n")

for table_number, table in enumerate(
    loaded_document.tables, start=1
):

    print(f"Top-level Table {table_number}")

    for row_number, row in enumerate(
        table.rows, start=1
    ):

        print(
            f"Row {row_number}:",
            [cell.text for cell in row.cells]
        )

        for cell_number, cell in enumerate(
            row.cells, start=1
        ):

            nested_tables = cell.tables

            for nested_number, nested in enumerate(
                nested_tables, start=1
            ):

                print(
                    f"  Nested table in row {row_number}, "
                    f"cell {cell_number}, table {nested_number}"
                )

                for nested_row_number, nested_row in enumerate(
                    nested.rows, start=1
                ):

                    print(
                        f"    Nested row {nested_row_number}:",
                        [nested_cell.text for nested_cell in nested_row.cells]
                    )


# Test the existing extractor
print("\n========== EXISTING EXTRACTOR OUTPUT ==========\n")

extracted_text = extract_docx(test_file)

print(extracted_text)

output_file = Path("nested_merged_tables_result.txt")

output_file.write_text(
    extracted_text,
    encoding="utf-8"
)

print("\nSaved:", output_file)
print("\nComplex table test completed.")
