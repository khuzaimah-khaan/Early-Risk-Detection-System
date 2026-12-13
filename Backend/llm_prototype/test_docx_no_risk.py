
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
# 2. LOAD NO-RISK DOCX DOCUMENT
# ==========================================

document_path = Path(r"D:\fyp files\no_risk_project.docx")

if not document_path.exists():
    raise FileNotFoundError(
        f"DOCX document not found: {document_path}"
    )

document_id = document_path.stem

print("Extracting no-risk DOCX document...")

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

Extract only relevant project indicators supported
by the supplied document.

Important rules:

1. Do not invent project concerns.
2. Do not report normal project activities as risks.
3. Approved requirements are not requirement uncertainty.
4. Completed tasks are not schedule delays.
5. Clearly assigned testing responsibilities are not
   testing ambiguity.
6. Do not interpret normal progress as a risk.
7. If there are no relevant concerns, return an empty
   indicators array.
8. Use exact evidence excerpts from the document.
9. Use the actual paragraph numbers and section labels.
10. Do not invent evidence or references.
11. Do not calculate likelihood, impact or severity.
12. Do not assign final risk scores.
13. Do not invent mitigation actions.

Document ID: {document_id}

Document text:

{document_text}
"""


# ==========================================
# 5. SEND DOCUMENT TO GEMINI
# ==========================================

print("\nSending no-risk DOCX to Gemini...")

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
# 7. CHECK NO-RISK TEST RESULT
# ==========================================

print("\n========== NO-RISK TEST RESULT ==========\n")

if len(result["indicators"]) == 0:

    print("PASS: Gemini detected no project indicators.")

    if len(validation_results) == 0:
        print("PASS: No evidence validation errors.")

    test_status = "PASS"

else:

    print("REVIEW REQUIRED: Gemini extracted indicators")
    print("from a document intended to represent normal progress.")

    test_status = "REVIEW_REQUIRED"

    for item in result["indicators"]:
        print("-", item["indicator"])


# ==========================================
# 8. SAVE RESULTS
# ==========================================

result["test_status"] = test_status

output_file = Path("docx_no_risk_test_result.json")

with open(output_file, "w", encoding="utf-8") as file:
    json.dump(
        result,
        file,
        indent=4,
        ensure_ascii=False
    )

print("\nResults saved to:", output_file)
print("Final test status:", test_status)
