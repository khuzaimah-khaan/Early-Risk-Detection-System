
import os
import json
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from extract_pdf import extract_pdf
from pdf_evidence_validator import validate_pdf_evidence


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
# 3. DEFINE GEMINI RESPONSE SCHEMA
# ==========================================

response_schema = {
    "type": "OBJECT",
    "properties": {
        "document_id": {"type": "STRING"},
        "indicators": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "indicator": {"type": "STRING"},
                    "description": {"type": "STRING"},
                    "evidence": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "page": {"type": "INTEGER"},
                                "section": {"type": "STRING"},
                                "excerpt": {"type": "STRING"}
                            },
                            "required": ["page", "section", "excerpt"]
                        }
                    },
                    "dependencies": {
                        "type": "ARRAY",
                        "items": {"type": "STRING"}
                    },
                    "uncertainty": {"type": "STRING"},
                    "missing_information": {
                        "type": "ARRAY",
                        "items": {"type": "STRING"}
                    },
                    "requires_review": {"type": "BOOLEAN"}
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
    "required": ["document_id", "indicators"]
}


# ==========================================
# 4. MAIN PDF ANALYSIS FUNCTION
# ==========================================

def main():

    input_file = Path("sample_project.pdf")
    output_file = Path("pdf_gemini_result.json")

    if not input_file.exists():
        raise FileNotFoundError(input_file)

    document_id = input_file.stem

    # Extract PDF text
    print("Extracting text from PDF...")

    document_text = extract_pdf(input_file)

    if not document_text.strip():
        raise ValueError("No text could be extracted from the PDF.")

    print("\n========== EXTRACTED PDF TEXT ==========\n")
    print(document_text)

    # Create Gemini prompt
    prompt = f"""
You are analysing a software project PDF document.

Extract relevant software project indicators from the supplied text.

REFERENCE RULES:

1. The document uses page markers such as [Page 1], [Page 2].
2. Every evidence item must refer to the exact supporting page.
3. Return page numbers as integers.
4. Return the associated section heading.
5. Use exact evidence excerpts copied from the supplied text.
6. Never invent page numbers, sections or evidence.

ANALYSIS RULES:

7. Only report information supported by the document.
8. Identify requirement uncertainty, schedule delays,
   dependencies and testing or quality concerns where supported.
9. Missing information is not automatically a confirmed risk.
10. Preserve ambiguity and contradictions.
11. Do not calculate likelihood, impact or severity.
12. Do not assign final risk scores.
13. Do not invent mitigation actions.
14. If no relevant indicators exist, return an empty list.

Document ID: {document_id}

Document text:

{document_text}
"""

    # Send to Gemini
    print("\nSending PDF content to Gemini...")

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

    print("\nGemini response received.")

    result = json.loads(response.text)

    # Validate evidence
    print("\nValidating evidence against original PDF...")

    validation_results = []

    for indicator in result.get("indicators", []):

        indicator_name = indicator.get("indicator", "")
        evidence_items = indicator.get("evidence", [])

        indicator_validations = []

        if not evidence_items:
            indicator["requires_review"] = True

        for evidence_index, evidence in enumerate(evidence_items, start=1):

            validation = validate_pdf_evidence(
                input_file,
                evidence
            )

            indicator_validations.append({
                "evidence_number": evidence_index,
                "page": evidence.get("page"),
                "section": evidence.get("section"),
                "excerpt": evidence.get("excerpt"),
                **validation
            })

            print(f"\nIndicator: {indicator_name}")
            print(f"Evidence number: {evidence_index}")
            print(f"Status: {validation['status']}")
            print(f"Checks: {validation['checks']}")

            if not validation["evidence_valid"]:
                indicator["requires_review"] = True

        validation_results.append({
            "indicator": indicator_name,
            "evidence_validation": indicator_validations
        })

    result["evidence_validation"] = validation_results

    # Display results
    print("\n========== GEMINI EXTRACTION RESULTS ==========\n")

    print(json.dumps(result, indent=4, ensure_ascii=False))

    # Save results
    with open(output_file, "w", encoding="utf-8") as file:
        json.dump(
            result,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nPDF analysis completed.")
    print(f"Results saved to: {output_file}")


# ==========================================
# 5. RUN ONLY WHEN EXECUTED DIRECTLY
# ==========================================

if __name__ == "__main__":
    main()
