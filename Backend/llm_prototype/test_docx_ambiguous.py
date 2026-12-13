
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
# 2. LOAD AMBIGUOUS DOCX DOCUMENT
# ==========================================

document_path = Path(r"D:\fyp files\ambiguous_project.docx")

if not document_path.exists():
    raise FileNotFoundError(
        f"DOCX document not found: {document_path}"
    )

document_id = document_path.stem

print("Extracting ambiguous DOCX document...")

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

Extract relevant project indicators supported by
the supplied document.

IMPORTANT RULES:

1. Only report information supported by the document.

2. Identify unclear, pending or undecided project matters.

3. Identify requirements that are awaiting client
   clarification.

4. Identify technical approaches where no final
   decision has been made.

5. Identify testing plans or arrangements that
   have not been finalised.

6. Do not interpret every missing detail as a
   confirmed project risk.

7. Clearly explain uncertainty and missing information.

8. For ambiguous or undecided indicators, set
   requires_review to true because human clarification
   is needed.

9. Do not set requires_review to false when the
   document explicitly shows unresolved ambiguity.

10. Use exact evidence excerpts from the document.

11. Use the actual paragraph numbers and section labels.

12. Do not invent evidence, paragraph numbers or sections.

13. Do not claim that a delay has occurred unless
    the document supports that conclusion.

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

print("\nSending ambiguous DOCX to Gemini...")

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
# 7. CHECK HUMAN REVIEW FLAGS
# ==========================================

print("\n========== HUMAN REVIEW CHECK ==========\n")

review_flags = []

for indicator in result["indicators"]:

    flag = indicator.get("requires_review", False)

    review_flags.append(flag)

    print("Indicator:", indicator["indicator"])
    print("Requires review:", flag)

all_review_required = (
    len(review_flags) > 0
    and all(review_flags)
)

print("\nAll indicators require review:", all_review_required)


# ==========================================
# 8. EVALUATE TEST RESULT
# ==========================================

print("\n========== AMBIGUOUS DOCX TEST ==========\n")

indicators_found = len(result["indicators"]) > 0

all_evidence_valid = (
    len(validation_results) == len(result["indicators"])
    and len(validation_results) > 0
    and all(
        item["evidence_valid"]
        for item in validation_results
    )
)

if (
    indicators_found
    and all_review_required
    and all_evidence_valid
):

    print("PASS: Ambiguous indicators were extracted.")
    print("PASS: All extracted evidence was validated.")
    print("PASS: All ambiguous indicators require human review.")

    test_status = "PASS"

else:

    print("REVIEW REQUIRED: One or more expected conditions failed.")

    if not indicators_found:
        print("- No indicators were extracted.")

    if not all_review_required:
        print("- Not all indicators were flagged for human review.")

    if not all_evidence_valid:
        print("- Some evidence failed validation.")

    test_status = "REVIEW_REQUIRED"


# ==========================================
# 9. SAVE RESULTS
# ==========================================

result["review_flag_check"] = {
    "all_indicators_require_review": all_review_required
}

result["test_status"] = test_status

output_file = Path("docx_ambiguous_test_result.json")

with open(output_file, "w", encoding="utf-8") as file:

    json.dump(
        result,
        file,
        indent=4,
        ensure_ascii=False
    )

print("\nResults saved to:", output_file)
print("Final test status:", test_status)
