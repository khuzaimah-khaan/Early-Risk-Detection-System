from app.services.docx_parser import extract_text_from_docx

file_path = "uploads/zainab demo file.docx"

text = extract_text_from_docx(file_path)

print("Extracted Word Document Text:")
print(text)