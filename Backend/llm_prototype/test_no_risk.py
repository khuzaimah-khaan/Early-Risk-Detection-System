
import json
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

from evidence_validator import validate_evidence


# Load Gemini API key
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY not found in .env file")


# Connect to Gemini
client = genai.Client(api_key=api_key)

MODEL_NAME = "gemini-3.5-flash-lite"


# Synthetic software project document.
# This document describes normal project progress.
document_id = "NO-RISK-TEST-001"

document_text = """
[Page 1]
Section: Project Overview

The software development project is progressing according
to the approved project plan.

The development team holds weekly progress meetings.
Project responsibilities have been assigned to team members.

[Page 2]
Section: Requirements

The client reviewed and approved the functional requirements.
The requirements document has been completed and shared
with the development team.

[Page 3]
Section: Project Schedule

Development activities are proceeding according to schedule.
The database integration task was completed as planned.
The project manager reviews progress every week.

[Page 4]
Section: Testing

The testing team has been assigned.
The system testing plan has been approved.
Acceptance testing will be conducted according to the
approved testing procedure.
"""


# Expected JSON structure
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
                                "page": {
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
                                "page",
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


# Strict extraction instructions
prompt = f"""
You are an information extraction assistant for a
Software Project Risk Detection System.

Analyse the supplied software project document.

IMPORTANT RULES:

1. Extract only genuine risk indicators explicitly
   supported by the document.
2. Do not invent risks.
3. Do not treat normal project activities as risks.
4. Do not interpret completed tasks as delays.
5. Do not interpret approved requirements as requirements risks.
6. Do not invent evidence, page numbers or sections.
7. If the document contains no identifiable risk indicators,
   return an empty indicators array.
8. Do not assign likelihood, impact or severity scores.
9. Do not generate mitigation actions.
10. Do not treat missing information as a confirmed risk.

Return only JSON matching the required schema.

Document ID: {document_id}

DOCUMENT TEXT:

{document_text}
"""


print("Sending no-risk document to Gemini...")

response = client.models.generate_content(
    model=MODEL_NAME,
    contents=prompt,
    config=types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=response_schema,
        temperature=0.1
    )
)


# Parse Gemini response
result = json.loads(response.text)

print("\n========== EXTRACTION RESULTS ==========\n")

print(json.dumps(result, indent=4))


# Verify returned document ID
if result.get("document_id") != document_id:
    raise ValueError("Returned document ID does not match!")


# Independently validate any extracted evidence
validation_results = validate_evidence(
    document_text,
    result.get("indicators", [])
)

print("\n========== EVIDENCE VALIDATION ==========\n")

for item in validation_results:
    print(f"Indicator: {item['indicator']}")
    print(f"Status: {item['status']}")
    print(f"Checks: {item['checks']}")
    print("-" * 50)


# Evaluate no-risk test
indicator_count = len(result.get("indicators", []))

print("\n========== NO-RISK TEST EVALUATION ==========\n")

if indicator_count == 0:
    print("PASS: Gemini returned zero risk indicators.")
    print("No unsupported risks were generated.")
else:
    print(f"REVIEW REQUIRED: Gemini extracted {indicator_count} indicator(s).")
    print("Check whether each finding is genuinely supported by the document.")


# Save results separately
with open("no_risk_test_result.json", "w", encoding="utf-8") as file:
    json.dump(
        {
            "test_document_id": document_id,
            "indicator_count": indicator_count,
            "extraction": result,
            "evidence_validation": validation_results
        },
        file,
        indent=4,
        ensure_ascii=False
    )

print("\nResults saved to no_risk_test_result.json")
