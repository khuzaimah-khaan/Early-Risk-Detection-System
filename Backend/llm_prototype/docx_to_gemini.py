
import os
import json
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from extract_docx import extract_docx
from docx_evidence_validator import validate_docx_evidence


# ==========================================
# 1. LOAD GEMINI API KEY
# ==========================================

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY not found in .env")


# ==========================================
# 2. CONNECT TO GEMINI
# ==========================================

client = genai.Client(api_key=api_key)

MODEL_NAME = "gemini-3.5-flash-lite"


# ==========================================
# 3. SELECT WORD DOCUMENT
# ==========================================

input_file = Path(r"D:\fyp files\sample_project.docx")

output_file = Path("docx_gemini_result.json")

if not input_file.exists():
    raise FileNotFoundError(
        f"Word document not found: {input_file}"
    )

document_id = input_file.stem


# ==========================================
# 4. EXTRACT DOCX TEXT
# ==========================================

print("Extracting text from Word document...")

document_text = extract_docx(input_file)

if not document_text.strip():
    raise ValueError("No text could be extracted from the DOCX file.")

print("\n========== EXTRACTED DOCX TEXT ==========\n")
print(document_text)


# ==========================================
# 5. DEFINE GEMINI RESPONSE SCHEMA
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
# 6. INSTRUCTIONS FOR GEMINI
# ==========================================

prompt = f"""
You are analysing a software project document.

Extract relevant software project indicators from the supplied text.

IMPORTANT DOCUMENT REFERENCE RULES:

1. The supplied document uses paragraph markers such as
   [Paragraph 1], [Paragraph 2], and so on.

2. Every evidence item must refer to the exact paragraph
   containing the supporting information.

3. Return the paragraph number as an integer.
   For example, [Paragraph 3] means paragraph: 3.

4. Return the section heading associated with that paragraph.
   For example: Project Requirements.

5. Use exact evidence excerpts copied from the supplied text.

6. Do not invent paragraph numbers, section names or evidence.

7. Do not use page numbers. Actual page numbers are not
   available from this paragraph-based extraction.

ANALYSIS RULES:

8. Only report information supported by the document.

9. Identify requirement uncertainty, schedule delays,
   dependencies and testing or quality concerns where supported.

10. Missing information is not automatically a confirmed risk.

11. Report uncertainty and information that needs clarification.

12. If information is ambiguous or contradictory, preserve
    that uncertainty and set requires_review to true.

13. Do not calculate likelihood, impact or severity.

14. Do not assign final risk scores.

15. Do not invent mitigation actions.

16. If no relevant indicators exist, return an empty list.

Document ID: {document_id}

Document text:

{document_text}
"""


# ==========================================
# 7. SEND DOCUMENT TO GEMINI
# ==========================================

print("\nSending DOCX content to Gemini...")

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


# ==========================================
# 8. PARSE GEMINI RESPONSE
# ==========================================

print("\nGemini response received.")

result = json.loads(response.text)


# ==========================================
# 9. VALIDATE EVIDENCE INDEPENDENTLY
# ==========================================

print("\nValidating extracted evidence...")

validation_results = validate_docx_evidence(
    document_text,
    result["indicators"]
)

print("\n========== EVIDENCE VALIDATION ==========\n")

for item in validation_results:

    print(f"Indicator: {item['indicator']}")
    print(f"Status: {item['status']}")
    print(f"Checks: {item['checks']}")
    print("-" * 50)


# Attach validation results to final output
result["evidence_validation"] = validation_results


# ==========================================
# 10. DISPLAY FINAL RESULTS
# ==========================================

print("\n========== GEMINI EXTRACTION RESULTS ==========\n")

print(
    json.dumps(
        result,
        indent=4,
        ensure_ascii=False
    )
)


# ==========================================
# 11. SAVE RESULTS
# ==========================================

with open(output_file, "w", encoding="utf-8") as file:

    json.dump(
        result,
        file,
        indent=4,
        ensure_ascii=False
    )

print("\nDOCX analysis completed.")
print(f"Results saved to: {output_file}")
