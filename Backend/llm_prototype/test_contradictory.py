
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


document_id = "CONTRADICTORY-TEST-001"

document_text = """
[Page 1]
Section: Project Schedule

The approved project schedule states that database integration
is planned to be completed by Week 4.

[Page 2]
Section: Project Progress

The latest project progress report states that database integration
has been postponed until Week 7 due to unresolved technical issues.

[Page 3]
Section: Management Update

The project manager states that the original project schedule
is still being followed and database integration remains on track
for completion in Week 4.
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

# Extraction instructions
prompt = f"""
You are an information extraction assistant for a
Software Project Risk Detection System.

Analyse the supplied document carefully.

IMPORTANT RULES:

1. Extract only project concerns supported by explicit
   statements in the document.

2. Carefully check whether different pages contain
   contradictory or conflicting information.

3. If two or more statements conflict, do not choose
   one statement as correct.

4. Identify the contradiction clearly in the indicator
   description.

5. Include separate evidence entries for each conflicting
   statement, preserving the correct page and section.

6. Copy evidence excerpts VERBATIM from the document.
   Do not paraphrase, rewrite, join words or correct grammar.

7. Preserve uncertainty and explain what information
   needs clarification.

8. Every indicator involving contradictory information
   MUST have "requires_review": true.

9. Do not invent facts, dates, explanations or evidence.

10. Do not assume that the latest statement is necessarily
    correct unless the document explicitly confirms it.

11. If statements do not actually contradict each other,
    do not falsely label them as contradictory.

12. Do not assign likelihood, impact or severity.

13. Do not generate mitigation actions.

Return only JSON matching the required schema.

Document ID: {document_id}

DOCUMENT TEXT:

{document_text}
"""

print("Sending contradictory document to Gemini...")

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
print("\n========== CONTRADICTORY TEST EXTRACTION ==========\n")

print(json.dumps(result, indent=4))


print("\n========== EVIDENCE VALIDATION ==========\n")

for item in validation_results:
    print(f"Indicator: {item['indicator']}")
    print(f"Status: {item['status']}")
    print(f"Checks: {item['checks']}")
    print("-" * 50)


# Basic test evaluation
print("\n========== CONTRADICTORY TEST EVALUATION ==========\n")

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
    "contradictory_test_result.json",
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

print("Results saved to contradictory_test_result.json")
