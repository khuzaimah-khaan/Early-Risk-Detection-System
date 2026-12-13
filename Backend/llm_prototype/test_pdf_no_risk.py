
import json
from pathlib import Path

from extract_pdf import extract_pdf
from pdf_to_gemini import (
    client,
    MODEL_NAME,
    response_schema
)
from google.genai import types


# ==========================================
# 1. LOAD PDF
# ==========================================

input_file = Path("no_risk_project.pdf")

if not input_file.exists():
    raise FileNotFoundError(input_file)

document_id = input_file.stem

document_text = extract_pdf(input_file)

if not document_text.strip():
    raise ValueError("No text extracted from PDF.")

print("\n========== NO-RISK PDF TEXT ==========\n")
print(document_text)


# ==========================================
# 2. CREATE PROMPT
# ==========================================

prompt = f"""
You are analysing a software project document.

Extract relevant software project indicators from the supplied text.

REFERENCE RULES:
1. The document uses markers such as [Page 1].
2. Every evidence item must refer to the exact page.
3. Return page numbers as integers.
4. Return the section heading associated with the evidence.
5. Use exact excerpts copied from the document.
6. Never invent evidence or page references.

ANALYSIS RULES:
7. Only report information supported by the document.
8. Identify requirements uncertainty, schedule delays,
   dependencies and testing or quality concerns where supported.
9. Missing information is not automatically a confirmed risk.
10. Do not invent risks.
11. Do not calculate likelihood, impact or severity.
12. If no relevant indicators exist, return an empty list.

Document ID: {document_id}

Document text:
{document_text}
"""


# ==========================================
# 3. SEND TO GEMINI
# ==========================================

print("\nSending no-risk PDF to Gemini...")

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


# ==========================================
# 4. CHECK EXPECTED RESULT
# ==========================================

indicators = result.get("indicators", [])

print("\n========== NO-RISK TEST RESULT ==========\n")

print(f"Document ID: {result.get('document_id')}")
print(f"Indicators detected: {len(indicators)}")

if len(indicators) == 0:
    test_status = "PASS"
    print("Result: PASS - No indicators detected.")
else:
    test_status = "REVIEW"
    print("Result: REVIEW - Gemini detected possible indicators.")

    for indicator in indicators:
        print(f"- {indicator.get('indicator')}")


# ==========================================
# 5. SAVE RESULTS
# ==========================================

result["test_status"] = test_status

output_file = Path("pdf_no_risk_test_result.json")

with open(output_file, "w", encoding="utf-8") as file:
    json.dump(
        result,
        file,
        indent=4,
        ensure_ascii=False
    )

print(f"\nResults saved to: {output_file}")
