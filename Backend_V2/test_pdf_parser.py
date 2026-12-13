from app.services.pdf_parser import extract_text_from_pdf

file_path = "uploads/zainab demo file.pdf"

pages = extract_text_from_pdf(file_path)

for page in pages:
    print(f"\nPage Number: {page['page_number']}")
    print(page["text"])