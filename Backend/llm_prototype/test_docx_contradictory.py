
import os
import json

from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

from extract_docx import extract_docx
from evidence_validator import validate_docx_evidence


# ==========================================
# 1. LOAD GEMINI API KEY
# ==========================================

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY not found in .env")

client = genai.Client(api_key=api_key)

MODEL_NAME = "gemini-3.5-flash-lite"


# ==========================================
# 2. LOAD CONTRADICTORY DOCX
# ==========================================

document_path = Path(
    r"D:\fyp files\contradictory_project.docx"
)

if not document_path.exists():
    raise FileNotFoundError(
        f"DOCX document not found: {document_path}"
    )

document_id = document_path.stem

print("Extracting contradictory DOCX document...")

document_text = extract_docx(document_path)

print("\n========== EXTRACTED DOCUMENT ==========\n")
print(document_text)


# ==========================================
# 3. DEFINE GEMINI RESPONSE SCHEMA
# ==========================================

response_schema = {
    "type": "OBJECT",
    "properties": {
        "document_id": {
            "type": "STRING"
        },
        "indicators": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "indicator": {
                        "type": "STRING"
                    },
                    "description": {
                        "type": "STRING"
                    },
                    "evidence": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "paragraph": {
                                    "type": "INTEGER"
                                },
                                "section": {
                                    "type": "STRING"
                                },
                                "excerpt": {
                                    "type": "STRING"
                                }
                            },
                            "required": [
                                "paragraph",
                                "section",
                                "excerpt"
                            ]
                        }
                    },
                    "dependencies": {
                        "type": "ARRAY",
                        "items": {
                            "type": "STRING"
                        }
                    },
                    "uncertainty": {
                        "type": "STRING"
                    },
                    "missing_information": {
                        "type": "ARRAY",
                        "items": {
                            "type": "STRING"
                        }
                    },
                    "requires_review": {
                        "type": "BOOLEAN"
                    }
                },
                "required": [
                    "indicator",
                    "description",
                    "evidence",
                    "dependencies",
                    "uncertainty",
                    "missing_information",
                    "requires_review"
                ]
            }
        }
    },
    "required": [
        "document_id",
        "indicators"
    ]
}


# ==========================================
# 4. PREPARE GEMINI PROMPT
# ==========================================

prompt = f"""
You are analysing a software project status document.

Your task is to identify project indicators, especially
contradictions between different statements.

IMPORTANT RULES:

1. Only report information supported by the document.

2. Carefully compare statements across different sections.

3. Identify conflicting project dates, task statuses,
   progress reports and management updates.

4. In this document, pay particular attention to
   conflicting database integration completion dates.

5. If two or more statements contradict each other,
   identify them as a contradiction requiring review.

6. Do not arbitrarily choose one statement as correct.

7. Preserve separate evidence entries for the conflicting
   statements.

8. Each evidence entry must use the actual paragraph number,
   section label and exact excerpt from the document.

9. Explain why the statements contradict each other.

10. Explain what information is needed to resolve
    the contradiction.

11. Set requires_review to true for contradictions.

12. Do not invent evidence, paragraph numbers or sections.

13. Do not assume that the latest statement is automatically
    correct.

14. Do not calculate likelihood, impact or severity.

15. Do not assign final risk scores.

16. Do not invent mitigation actions.

17. If no relevant indicators exist, return an empty list.

Document ID: {document_id}

Document text:

{document_text}
"""


# ==========================================
# 5. SEND DOCUMENT TO GEMINI
# ==========================================

print("\nSending contradictory DOCX to Gemini...")

response = client.models.generate_content(
    model=MODEL_NAME,
    contents=prompt,
    config=types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=response_schema,
        temperature=0.1
    )
)

if not response.text:
    raise RuntimeError("Gemini returned an empty response.")

result = json.loads(response.text)

print("\nGemini response received.")


# ==========================================
# 6. VALIDATE EXTRACTED EVIDENCE
# ==========================================

print("\nValidating extracted evidence...")

validation_results = validate_docx_evidence(
    document_text,
    result["indicators"]
)

result["evidence_validation"] = validation_results

for item in validation_results:

    print("\nIndicator:", item["indicator"])
    print("Status:", item["status"])
    print("Checks:", item["checks"])


# ==========================================
# 7. CHECK CONTRADICTION EVIDENCE
# ==========================================

print("\n========== CONTRADICTION CHECK ==========\n")

contradiction_found = False
all_review_required = True

for indicator in result["indicators"]:

    name = indicator.get("indicator", "")
    description = indicator.get("description", "")
    uncertainty = indicator.get("uncertainty", "")

    combined_text = (
        name + " " + description + " " + uncertainty
    ).casefold()

    evidence = indicator.get("evidence", [])

    requires_review = indicator.get(
        "requires_review", False
    )

    print("Indicator:", name)
    print("Evidence entries:", len(evidence))
    print("Requires review:", requires_review)

    # Look for an indicator that describes a contradiction.
    is_contradiction = any(
        word in combined_text
        for word in [
            "contradict",
            "conflict",
            "inconsistent",
            "discrepancy"
        ]
    )

    if is_contradiction and len(evidence) >= 2:
        contradiction_found = True

    if not requires_review:
        all_review_required = False


# ==========================================
# 8. CHECK EVIDENCE VALIDATION
# ==========================================

all_evidence_valid = (
    len(validation_results) == len(result["indicators"])
    and len(validation_results) > 0
    and all(
        item["evidence_valid"]
        for item in validation_results
    )
)


# ==========================================
# 9. EVALUATE TEST
# ==========================================

print("\n========== CONTRADICTORY DOCX TEST ==========\n")

if (
    contradiction_found
    and all_review_required
    and all_evidence_valid
):

    print("PASS: Contradictory information was identified.")
    print("PASS: Conflicting evidence was preserved.")
    print("PASS: All extracted evidence was validated.")
    print("PASS: Human review was required.")

    test_status = "PASS"

else:

    print("REVIEW REQUIRED: One or more expected conditions failed.")

    if not contradiction_found:
        print("- No contradiction with at least two evidence entries found.")

    if not all_review_required:
        print("- One or more indicators were not flagged for review.")

    if not all_evidence_valid:
        print("- One or more evidence entries failed validation.")

    test_status = "REVIEW_REQUIRED"


# ==========================================
# 10. SAVE RESULTS
# ==========================================

result["contradiction_check"] = {
    "contradiction_with_multiple_evidence": contradiction_found,
    "all_indicators_require_review": all_review_required,
    "all_evidence_valid": all_evidence_valid
}

result["test_status"] = test_status

output_file = Path(
    "docx_contradictory_test_result.json"
)

with open(output_file, "w", encoding="utf-8") as file:

    json.dump(
        result,
        file,
        indent=4,
        ensure_ascii=False
    )

print("\nResults saved to:", output_file)
print("Final test status:", test_status)
