
import pymupdf
import re
from pathlib import Path


def normalize_text(text):
    """Normalize whitespace without changing the actual words."""
    return re.sub(r"\s+", " ", text).strip().casefold()


def validate_pdf_evidence(pdf_path, evidence):

    pdf_path = Path(pdf_path)

    if not pdf_path.exists():
        raise FileNotFoundError(pdf_path)

    document = pymupdf.open(pdf_path)

    try:
        page_number = evidence.get("page")
        section = evidence.get("section", "")
        excerpt = evidence.get("excerpt", "")

        checks = {
            "page_exists": False,
            "section_exists": False,
            "excerpt_exists": False
        }

        if (
            not isinstance(page_number, int)
            or isinstance(page_number, bool)
            or page_number < 1
            or page_number > len(document)
        ):
            return {
                "evidence_valid": False,
                "status": "REQUIRES_REVIEW",
                "checks": checks
            }

        checks["page_exists"] = True

        page_text = document[page_number - 1].get_text("text")

        normalized_page = normalize_text(page_text)

        if not isinstance(section, str) or not section.strip():
            return {
                "evidence_valid": False,
                "status": "REQUIRES_REVIEW",
                "checks": checks
            }

        checks["section_exists"] = (
            normalize_text(section) in normalized_page
        )

        if not isinstance(excerpt, str) or not excerpt.strip():
            return {
                "evidence_valid": False,
                "status": "REQUIRES_REVIEW",
                "checks": checks
            }

        checks["excerpt_exists"] = (
            normalize_text(excerpt) in normalized_page
        )

        valid = all(checks.values())

        return {
            "evidence_valid": valid,
            "status": (
                "VALIDATED" if valid
                else "REQUIRES_REVIEW"
            ),
            "checks": checks
        }

    finally:
        document.close()
