
import re


def validate_evidence(document_text, indicators):
    """
    Verify that each extracted evidence excerpt,
    page number and section exist in the original text.
    """

    pages = {}

    # Split document using page markers
    matches = list(re.finditer(
        r"\[Page\s+(\d+)\]",
        document_text
    ))

    for index, match in enumerate(matches):
        page_number = int(match.group(1))

        start = match.end()
        end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(document_text)
        )

        pages[page_number] = document_text[start:end]

    validation_results = []

    for indicator in indicators:
        evidence_items = indicator.get("evidence", [])
        evidence_checks = []

        for evidence in evidence_items:
            page = evidence.get("page")
            section = evidence.get("section", "")
            excerpt = evidence.get("excerpt", "")

            page_text = pages.get(page, "")

            page_exists = bool(page_text)

            section_exists = (
                bool(section)
                and f"Section: {section}".casefold()
                in page_text.casefold()
            )

            # Normalise whitespace before comparison
            normalised_excerpt = " ".join(excerpt.split())
            normalised_page = " ".join(page_text.split())

            excerpt_exists = (
                bool(normalised_excerpt)
                and normalised_excerpt in normalised_page
             )

            evidence_checks.append({
                "page_exists": page_exists,
                "section_exists": section_exists,
                "excerpt_exists": excerpt_exists,
                "valid": (
                    page_exists
                    and section_exists
                    and excerpt_exists
                )
            })

        all_valid = (
            bool(evidence_checks)
            and all(check["valid"] for check in evidence_checks)
        )

        validation_results.append({
            "indicator": indicator.get("indicator"),
            "evidence_valid": all_valid,
            "status": (
                "VALIDATED"
                if all_valid
                else "REQUIRES_REVIEW"
            ),
            "checks": evidence_checks
        })

    return validation_results


def validate_docx_evidence(document_text, indicators):
    """
    Validate DOCX evidence using paragraph references.

    Checks:
    - Paragraph exists
    - Section exists
    - Evidence excerpt exists in the referenced paragraph
    """

    paragraphs = {}

    current_paragraph = None

    for line in document_text.splitlines():

        line = line.strip()

        if line.startswith("[Paragraph ") and line.endswith("]"):

            try:
                current_paragraph = int(
                    line.replace("[Paragraph ", "").replace("]", "")
                )

                paragraphs[current_paragraph] = ""

            except ValueError:
                current_paragraph = None

        elif current_paragraph is not None:

            if line:
                paragraphs[current_paragraph] += " " + line

    validation_results = []

    for indicator in indicators:

        evidence_items = indicator.get("evidence", [])

        evidence_checks = []

        for evidence in evidence_items:

            paragraph = evidence.get("paragraph")

            section = evidence.get("section", "")

            excerpt = evidence.get("excerpt", "")

            paragraph_text = paragraphs.get(paragraph, "")

            paragraph_exists = paragraph in paragraphs

            section_exists = (
                bool(section)
                and section.casefold() in document_text.casefold()
            )

            normalised_excerpt = " ".join(excerpt.split())

            normalised_paragraph = " ".join(
                paragraph_text.split()
            )

            excerpt_exists = (
                bool(normalised_excerpt)
                and normalised_excerpt.casefold()
                in normalised_paragraph.casefold()
            )

            evidence_checks.append({
                "paragraph": paragraph,
                "paragraph_exists": paragraph_exists,
                "section_exists": section_exists,
                "excerpt_exists": excerpt_exists,
                "valid": (
                    paragraph_exists
                    and section_exists
                    and excerpt_exists
                )
            })

        all_valid = (
            bool(evidence_checks)
            and all(check["valid"] for check in evidence_checks)
        )

        validation_results.append({
            "indicator": indicator.get("indicator"),
            "evidence_valid": all_valid,
            "status": (
                "VALIDATED"
                if all_valid
                else "REQUIRES_REVIEW"
            ),
            "checks": evidence_checks
        })

    return validation_results
