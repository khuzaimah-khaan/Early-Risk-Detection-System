from app.services.xlsx_parser import extract_text_from_xlsx

file_path = "uploads/zainab demo file.xlsx"

text = extract_text_from_xlsx(file_path)

print("Extracted Excel Document Text:")
print(text)