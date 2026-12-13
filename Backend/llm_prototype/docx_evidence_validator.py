
import re


def validate_docx_evidence(extracted_text, indicators):
    """
    Validate Gemini evidence against the paragraphs extracted
    from a DOCX file.

    Checks:
    1. The paragraph reference exists.
    2. The section matches the paragraph's actual section.
    3. The evidence excerpt exists in that paragraph.
    """

    matches = list(re.finditer(
        r"\[Paragraph\s+(\d+)\]\s*\n",
        extracted_text
    ))

    paragraphs = {}
    current_section = "Document introduction"

    for index, match in enumerate(matches):

        paragraph_number = int(match.group(1))

        start = match.end()

        end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(extracted_text)
        )

        paragraph_text = extracted_text[start:end].strip()

        # Detect numbered section headings, e.g.
        # "1. Project Requirements"
        heading_match = re.match(
            r"^\d+[\.)]\s+(.+)$",
            paragraph_text
        )

        if heading_match:
            current_section = heading_match.group(1).strip()

        paragraphs[paragraph_number] = {
            "text": paragraph_text,
            "section": current_section
        }

    validation_results = []

    for indicator in indicators:

        evidence_items = indicator.get("evidence", [])
        evidence_checks = []

        for evidence in evidence_items:

            paragraph_number = evidence.get("paragraph")
            section = evidence.get("section", "")
            excerpt = evidence.get("excerpt", "")

            paragraph = paragraphs.get(paragraph_number)

            paragraph_exists = paragraph is not None

            actual_section = (
                paragraph["section"]
                if paragraph_exists
                else ""
            )

            section_exists = (
                paragraph_exists
                and bool(section.strip())
                and section.strip().casefold()
                == actual_section.casefold()
            )

            normalised_excerpt = " ".join(excerpt.split())

            normalised_paragraph = (
                " ".join(paragraph["text"].split())
                if paragraph_exists
                else ""
            )

            excerpt_exists = (
                bool(normalised_excerpt)
                and normalised_excerpt in normalised_paragraph
            )

            evidence_checks.append({
                "paragraph": paragraph_number,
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
