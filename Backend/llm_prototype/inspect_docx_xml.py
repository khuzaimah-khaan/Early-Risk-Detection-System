
from docx import Document
from pathlib import Path
from lxml import etree


document_paths = [
    Path(r"D:\fyp files\no_risk_project.docx"),
    Path(r"D:\fyp files\ambiguous_project.docx"),
    Path(r"D:\fyp files\contradictory_project.docx")
]

namespace = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
}


for file_path in document_paths:

    print("\n" + "=" * 75)
    print("DOCUMENT:", file_path.name)
    print("=" * 75)

    if not file_path.exists():
        print("File not found.")
        continue

    document = Document(file_path)

    for number, paragraph in enumerate(
        document.paragraphs, start=1
    ):

        text = paragraph.text.strip()

        if not text:
            continue

        print(f"\nParagraph {number}")
        print("PARAGRAPH TEXT:", repr(text))

        # Inspect the original XML text elements
        xml_paragraph = paragraph._p

        text_nodes = xml_paragraph.xpath(
            ".//w:t"
        )

        print("ORIGINAL XML TEXT NODES:")

        for index, node in enumerate(text_nodes, start=1):

            print(
                f"  Node {index}: {repr(node.text)}"
            )

        # Inspect XML structure for special elements
        print("XML ELEMENTS:")

        for element in xml_paragraph.iter():

            tag = etree.QName(element).localname

            if tag in ["tab", "br", "cr", "hyperlink"]:
                print(" ", tag)

print("\nXML INSPECTION COMPLETED.")
