
from docx import Document
from pathlib import Path

from extract_docx import extract_docx


# Create a controlled DOCX test document
test_file = Path("complex_structure_test.docx")

document = Document()

document.add_heading(
    "Software Project Status Report", level=1
)

document.add_heading(
    "1. Project Schedule", level=2
)

document.add_paragraph(
    "The project is currently behind its approved schedule."
)

document.add_paragraph(
    "Database integration has not been completed."
)

document.add_heading(
    "2. Resource Allocation", level=2
)

table = document.add_table(
    rows=1,
    cols=3
)

table.style = "Table Grid"

headers = table.rows[0].cells

headers[0].text = "Task"
headers[1].text = "Assigned Team"
headers[2].text = "Status"

row = table.add_row().cells

row[0].text = "Database Integration"
row[1].text = "Backend Team"
row[2].text = "Delayed"

row = table.add_row().cells

row[0].text = "System Testing"
row[1].text = "QA Team"
row[2].text = "Not Started"

document.add_heading(
    "3. Testing Observations", level=2
)

document.add_paragraph(
    "The QA team has not received the final testing schedule."
)

document.save(test_file)

print("Test DOCX created:", test_file)


# Run the existing extraction function
extracted_text = extract_docx(test_file)

print("\n========== EXTRACTED DOCUMENT ==========\n")
print(extracted_text)

print("\n========================================")

# Save the extracted result
output_file = Path("complex_structure_extracted.txt")

output_file.write_text(
    extracted_text,
    encoding="utf-8"
)

print("\nExtraction saved to:", output_file)
