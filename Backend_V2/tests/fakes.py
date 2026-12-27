"""Test doubles and generated sample files.  Only the Gemini *network call* is replaced: the prompt,
JSON parsing, schema checks and evidence validation under test are the real code."""
import io
import json
import re
from types import SimpleNamespace

import docx
import pymupdf
from openpyxl import Workbook


class FakeGeminiClient:
    """``responder(prompt) -> str | Exception``."""

    def __init__(self, responder):
        self.prompts: list[str] = []

        def generate_content(model, contents, config):
            self.prompts.append(contents)
            out = responder(contents)
            if isinstance(out, Exception):
                raise out
            return SimpleNamespace(text=out)

        self.models = SimpleNamespace(generate_content=generate_content)


# phrase in the document -> (indicator type, assertion)
REPLAY = [
    ("Final approval of the remaining requirements is still awaited.", "unapproved_requirements", "observed"),
    ("Database integration is two weeks behind the approved schedule.", "schedule_delay_reported", "observed"),
    ("The payment module is waiting for the vendor API key.", "unresolved_dependency_reported", "observed"),
    ("Nobody has been assigned to perform system testing.", "testing_gap_reported", "observed"),
    ("If the vendor is late the release could slip.", "schedule_delay_reported", "hypothetical"),
]


def replay_responder(prompt: str) -> str:
    """Answer like a well-behaved model: quote only phrases that are really in the prompt's blocks."""
    document_id = re.search(r'<document id="([^"]+)">', prompt).group(1)
    body = prompt.split(f'<document id="{document_id}">', 1)[1]
    blocks = re.findall(r"\[([\w.]+)\]\n(.*?)(?=\n\n\[[\w.]+\]\n|\n</document>)", body, re.S)
    items = []
    for chunk_id, text in blocks:
        flat = " ".join(text.split())
        for phrase, kind, assertion in REPLAY:
            if phrase in flat:
                items.append({"document_id": document_id, "type": kind, "assertion": assertion, "description": phrase,
                              "chunk_id": chunk_id, "evidence_excerpt": phrase, "extraction_confidence": 0.9,
                              "uncertainty": "", "dependencies": [], "missing_information": [], "requires_review": False})
    return json.dumps({"indicators": items})


def pdf_bytes(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_textbox(pymupdf.Rect(50, 50, 550, 780), text, fontsize=11)
    return doc.tobytes()


def docx_bytes(build) -> bytes:
    document = docx.Document()
    build(document)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def xlsx_bytes(rows: list[list], title: str = "Tasks") -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = title
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


STATUS_REPORT = ["Status report\n\nFinal approval of the remaining requirements is still awaited.\n\n"
                 "Database integration is two weeks behind the approved schedule.",
                 "Testing\n\nNobody has been assigned to perform system testing.\n\n"
                 "If the vendor is late the release could slip."]
