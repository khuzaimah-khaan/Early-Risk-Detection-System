
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from pathlib import Path


def extract_docx_advanced(file_path):

    document = Document(file_path)

    output = []
    paragraph_number = 0
    table_number = 0

    def process_table(table, table_path):

        table_output = []

        for row_number, row in enumerate(
            table.rows, start=1
        ):

            row_values = []
            nested_tables = []
            seen_cells = set()

            for column_number, cell in enumerate(
                row.cells, start=1
            ):

                # Use the underlying XML element as identity.
                # This avoids duplicate merged-cell references.
                cell_element = cell._tc

                if cell_element in seen_cells:
                    continue

                seen_cells.add(cell_element)

                row_values.append(cell.text.strip())

                # Remember nested tables for extraction
                for nested_number, nested_table in enumerate(
                    cell.tables, start=1
                ):

                    nested_path = (
                        f"{table_path}.R{row_number}"
                        f".C{column_number}.T{nested_number}"
                    )

                    nested_tables.append(
                        (nested_table, nested_path)
                    )

            table_output.append(
                f"[{table_path} Row {row_number}] "
                + " | ".join(row_values)
            )

            # Extract nested tables after their parent row
            for nested_table, nested_path in nested_tables:

                table_output.append(
                    f"[Nested {nested_path}]"
                )

                table_output.extend(
                    process_table(
                        nested_table,
                        nested_path
                    )
                )

        return table_output


    for item in document.iter_inner_content():

        if isinstance(item, Paragraph):

            text = item.text.strip()

            if text:
                paragraph_number += 1

                output.append(
                    f"[Paragraph {paragraph_number}]\n{text}"
                )

        elif isinstance(item, Table):

            table_number += 1

            table_path = f"Table {table_number}"

            output.append(f"[{table_path}]")

            output.extend(
                process_table(item, table_path)
            )

    return "\n\n".join(output)


if __name__ == "__main__":

    input_file = Path("nested_merged_tables_test.docx")

    if not input_file.exists():
        print("ERROR: Input DOCX not found.")
        raise SystemExit(1)

    extracted_text = extract_docx_advanced(input_file)

    print("\n========== ADVANCED DOCX EXTRACTION ==========\n")
    print(extracted_text)

    output_file = Path(
        "nested_merged_tables_advanced_result.txt"
    )

    output_file.write_text(
        extracted_text,
        encoding="utf-8"
    )

    print("\nSaved:", output_file)
