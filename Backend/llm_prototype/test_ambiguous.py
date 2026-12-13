
import json
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

from evidence_validator import validate_evidence


# Load API key
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY not found in .env file")


# Connect to Gemini
client = genai.Client(api_key=api_key)

MODEL_NAME = "gemini-3.5-flash-lite"


# Synthetic ambiguous software project document
document_id = "AMBIGUOUS-TEST-001"

document_text = """
[Page 1]
Section: Client Communication

The project manager contacted the client last week
to discuss the remaining requirements.

No response has been received from the client yet.
The team is currently waiting for further clarification.

[Page 2]
Section: Database Integration

The database integration approach is still under discussion.
The technical team is considering two possible approaches.
A final decision has not yet been made.

[Page 3]
Section: Testing Schedule

The testing schedule has not been finalised.
The project manager expects to discuss the schedule
with the testing team during the next meeting.

No testing delays have been reported so far.
"""


# JSON response schema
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


# Extraction instructions
prompt = f"""
You are an information extraction assistant for a
Software Project Risk Detection System.

Analyse the supplied document carefully.

IMPORTANT RULES:

1. Extract only possible project concerns supported by
   explicit statements in the document.

2. Distinguish confirmed facts from uncertain situations.

3. Do not claim that a delay has occurred unless the
   document explicitly provides evidence of a delay.

4. Do not treat every missing decision as a confirmed risk.

5. Preserve uncertainty in every relevant description.

6. Do not invent facts, evidence, dependencies or dates.

7. Every extracted indicator must have supporting evidence.

8. HUMAN REVIEW RULE:
   Every indicator extracted from an uncertain, incomplete,
   pending or undecided situation MUST have:
   "requires_review": true

9. Never set requires_review to false for an indicator
   that contains uncertainty or missing information.

10. If a statement is too vague to support a meaningful
    indicator, do not force an extraction.

11. Evidence excerpts must be copied VERBATIM from the
    supplied document. Do not paraphrase, rewrite, join
    words, remove spaces or correct grammar.

12. Preserve the original wording and spaces in excerpts.

13. Do not assign likelihood, impact or severity.

14. Do not generate mitigation actions.

Return only JSON matching the required schema.

Document ID: {document_id}

DOCUMENT TEXT:

{document_text}
"""

print("Sending ambiguous document to Gemini...")

response = client.models.generate_content(
    model=MODEL_NAME,
    contents=prompt,
    config=types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=response_schema,
        temperature=0.1
    )
)


# Parse response
result = json.loads(response.text)

if result.get("document_id") != document_id:
    raise ValueError("Returned document ID does not match!")


# Evidence validation
validation_results = validate_evidence(
    document_text,
    result.get("indicators", [])
)


# Display extraction
print("\n========== AMBIGUOUS TEST EXTRACTION ==========\n")

print(json.dumps(result, indent=4))


print("\n========== EVIDENCE VALIDATION ==========\n")

for item in validation_results:
    print(f"Indicator: {item['indicator']}")
    print(f"Status: {item['status']}")
    print(f"Checks: {item['checks']}")
    print("-" * 50)


# Basic test evaluation
print("\n========== AMBIGUOUS TEST EVALUATION ==========\n")

indicators = result.get("indicators", [])

if not indicators:
    print("No indicators extracted.")
    print("MANUAL REVIEW REQUIRED: Check whether possible concerns were missed.")
else:
    for item in indicators:
        print(f"Indicator: {item['indicator']}")
        print(f"Requires human review: {item['requires_review']}")
        print(f"Uncertainty: {item['uncertainty']}")
        print()


# Save results
with open(
    "ambiguous_test_result.json",
    "w",
    encoding="utf-8"
) as file:
    json.dump(
        {
            "test_document_id": document_id,
            "extraction": result,
            "evidence_validation": validation_results
        },
        file,
        indent=4,
        ensure_ascii=False
    )

print("Results saved to ambiguous_test_result.json")
