from evidence_validator import validate_evidence
import os
import json

from dotenv import load_dotenv
from google import genai
from google.genai import types

# Load API key
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY not found in .env")

# Connect to Gemini
client = genai.Client(api_key=api_key)

MODEL_NAME = "gemini-3.5-flash-lite"

# Synthetic software project document for testing
document_id = "SAMPLE-DOC-001"

document_text = """
[Page 1]
Section: Project Requirements

The project requirements are still being discussed.
Several functional requirements have not yet been approved
by the client. The development team is waiting for final
confirmation before completing the requirements document.

[Page 2]
Section: Project Schedule

The database integration task was planned for completion
in Week 4. It is now Week 6, and the integration work
has not been completed.

[Page 3]
Section: Testing

The project plan does not specify who will perform
system testing or how acceptance testing will be conducted.
"""

# Define the required JSON structure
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

# Instructions for the LLM
prompt = f"""
You are analysing a software project document.

Extract relevant project indicators from the supplied text.

Rules:
1. Only report information supported by the document.
2. Use exact evidence excerpts from the supplied text.
3. Use the page and section labels provided in the document.
4. Do not invent evidence, page numbers or sections.
5. Identify requirement uncertainty, schedule delays,
   dependencies and testing or quality concerns where supported.
6. Missing information is not automatically a confirmed risk.
7. Report uncertainty and information that needs clarification.
8. Do not calculate likelihood, impact or severity.
9. Do not assign final risk scores.
10. Do not invent mitigation actions.
11. If no relevant indicators exist, return an empty list.

Document ID: {document_id}

Document text:
{document_text}
"""

print("Sending document to Gemini...")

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

# Parse and validate JSON syntax
result = json.loads(response.text)
# Independently validate extracted evidence
validation_results = validate_evidence(
    document_text,
    result["indicators"]
)

print("\n========== EVIDENCE VALIDATION ==========\n")

for item in validation_results:
    print(f"Indicator: {item['indicator']}")
    print(f"Status: {item['status']}")
    print(f"Checks: {item['checks']}")
    print("-" * 50)

result["evidence_validation"] = validation_results

print("\n========== EXTRACTED INDICATORS ==========\n")
print(json.dumps(result, indent=4, ensure_ascii=False))

# Save output for inspection
with open("extraction_result.json", "w", encoding="utf-8") as file:
    json.dump(result, file, indent=4, ensure_ascii=False)

print("\nExtraction completed.")
print("Results saved to extraction_result.json")
