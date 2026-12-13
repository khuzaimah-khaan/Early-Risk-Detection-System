from app.services.document_parser import extract_document_text

files = [
    "uploads/zainab demo file.pdf",
    "uploads/zainab demo file.docx",
    "uploads/zainab demo file.xlsx"
]

for file_path in files:
    print("\n" + "=" * 50)
    print("FILE:", file_path)
    print("=" * 50)

    result = extract_document_text(file_path)

    if isinstance(result, list):
        for page in result:
            print(f"\nPage {page['page_number']}:")
            print(page["text"])
    else:
        print(result)