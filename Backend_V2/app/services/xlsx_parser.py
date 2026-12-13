from openpyxl import load_workbook


def extract_text_from_xlsx(file_path: str):
    """
    Extract text from an Excel workbook.
    """

    try:
        workbook = load_workbook(
            filename=file_path,
            data_only=True
        )

        extracted_data = []

        for sheet in workbook.worksheets:
            extracted_data.append(f"Sheet: {sheet.title}")

            for row in sheet.iter_rows(values_only=True):
                row_values = [
                    str(value)
                    for value in row
                    if value is not None
                ]

                if row_values:
                    extracted_data.append(" | ".join(row_values))

        workbook.close()

        return "\n".join(extracted_data)

    except Exception as error:
        raise ValueError(f"XLSX text extraction failed: {error}")