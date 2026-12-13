
from pdf_evidence_validator import validate_pdf_evidence
import json
from pathlib import Path


pdf_file = Path("sample_project.pdf")

if not pdf_file.exists():
    print("ERROR: sample_project.pdf not found.")
    raise SystemExit(1)


test_cases = [

    {
        "name": "Valid PDF evidence",
        "evidence": {
            "page": 1,
            "section": "Project Requirements",
            "excerpt": (
                "The client has not approved the "
                "remaining software requirements."
            )
        },
        "expected": "VALIDATED"
    },

    {
        "name": "Fabricated evidence",
        "evidence": {
            "page": 1,
            "section": "Project Requirements",
            "excerpt": "The client approved all requirements."
        },
        "expected": "REQUIRES_REVIEW"
    },

    {
        "name": "Invalid page number",
        "evidence": {
            "page": 99,
            "section": "Project Requirements",
            "excerpt": (
                "The client has not approved the "
                "remaining software requirements."
            )
        },
        "expected": "REQUIRES_REVIEW"
    },

    {
        "name": "Incorrect section",
        "evidence": {
            "page": 1,
            "section": "Budget",
            "excerpt": (
                "The client has not approved the "
                "remaining software requirements."
            )
        },
        "expected": "REQUIRES_REVIEW"
    },

    {
        "name": "Correct excerpt on wrong page",
        "evidence": {
            "page": 2,
            "section": "Project Schedule",
            "excerpt": (
                "The client has not approved the "
                "remaining software requirements."
            )
        },
        "expected": "REQUIRES_REVIEW"
    }
]


print("\n========== PDF EVIDENCE VALIDATION ==========\n")

results = []

for test in test_cases:

    actual = validate_pdf_evidence(
        pdf_file,
        test["evidence"]
    )

    passed = actual["status"] == test["expected"]

    result = {
        "test": test["name"],
        "expected": test["expected"],
        "actual": actual["status"],
        "result": "PASS" if passed else "FAIL",
        "checks": actual["checks"]
    }

    results.append(result)

    print("Test:", test["name"])
    print("Expected:", test["expected"])
    print("Actual:", actual["status"])
    print("Result:", result["result"])
    print("Checks:", actual["checks"])
    print("-" * 60)


passed_count = sum(
    1 for result in results
    if result["result"] == "PASS"
)

output_file = Path("pdf_evidence_validation_result.json")

output_file.write_text(
    json.dumps(results, indent=4),
    encoding="utf-8"
)

print("\n========== FINAL SUMMARY ==========")
print("Tests passed:", passed_count)
print("Total tests:", len(results))

if passed_count == len(results):
    print("FINAL RESULT: PASS")
else:
    print("FINAL RESULT: FAIL")

print("\nResults saved to:", output_file)
