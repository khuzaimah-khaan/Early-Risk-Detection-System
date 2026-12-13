
import json

from evidence_validator import validate_docx_evidence


# ==========================================
# 1. CONTROLLED SOURCE DOCUMENT
# ==========================================

document_text = """
[Paragraph 1]
Software Project Status Report

[Paragraph 2]
1. Project Requirements

[Paragraph 3]
The client has not approved the remaining software requirements.
The development team is waiting for further clarification.

[Paragraph 4]
2. Project Schedule

[Paragraph 5]
Database integration was planned for Week 4.
The task is currently incomplete.
"""


# ==========================================
# 2. DEFINE TEST CASES
# ==========================================

test_cases = [

    {
        "name": "Valid evidence",
        "expected_status": "VALIDATED",
        "indicator": {
            "indicator": "Unapproved Requirements",
            "evidence": [
                {
                    "paragraph": 3,
                    "section": "Project Requirements",
                    "excerpt": (
                        "The client has not approved the remaining "
                        "software requirements."
                    )
                }
            ]
        }
    },

    {
        "name": "Fabricated evidence",
        "expected_status": "REQUIRES_REVIEW",
        "indicator": {
            "indicator": "Fabricated Requirements",
            "evidence": [
                {
                    "paragraph": 3,
                    "section": "Project Requirements",
                    "excerpt": (
                        "The client has approved all software requirements."
                    )
                }
            ]
        }
    },

    {
        "name": "Invalid paragraph number",
        "expected_status": "REQUIRES_REVIEW",
        "indicator": {
            "indicator": "Invalid Paragraph Reference",
            "evidence": [
                {
                    "paragraph": 99,
                    "section": "Project Requirements",
                    "excerpt": (
                        "The client has not approved the remaining "
                        "software requirements."
                    )
                }
            ]
        }
    },

    {
        "name": "Incorrect section reference",
        "expected_status": "REQUIRES_REVIEW",
        "indicator": {
            "indicator": "Incorrect Section Reference",
            "evidence": [
                {
                    "paragraph": 3,
                    "section": "Budget",
                    "excerpt": (
                        "The client has not approved the remaining "
                        "software requirements."
                    )
                }
            ]
        }
    },

    {
        "name": "Correct excerpt with wrong paragraph",
        "expected_status": "REQUIRES_REVIEW",
        "indicator": {
            "indicator": "Wrong Paragraph Evidence",
            "evidence": [
                {
                    "paragraph": 5,
                    "section": "Project Requirements",
                    "excerpt": (
                        "The client has not approved the remaining "
                        "software requirements."
                    )
                }
            ]
        }
    }
]


# ==========================================
# 3. RUN VALIDATION TESTS
# ==========================================

print("\n========== DOCX EVIDENCE REJECTION TEST ==========\n")

test_results = []

for test_case in test_cases:

    validation = validate_docx_evidence(
        document_text,
        [test_case["indicator"]]
    )

    actual_status = validation[0]["status"]

    passed = (
        actual_status == test_case["expected_status"]
    )

    test_results.append({
        "test": test_case["name"],
        "expected": test_case["expected_status"],
        "actual": actual_status,
        "passed": passed,
        "checks": validation[0]["checks"]
    })

    print("Test:", test_case["name"])
    print("Expected:", test_case["expected_status"])
    print("Actual:", actual_status)
    print("Result:", "PASS" if passed else "FAIL")
    print("Checks:", validation[0]["checks"])
    print("-" * 60)


# ==========================================
# 4. FINAL TEST SUMMARY
# ==========================================

passed_tests = sum(
    1 for result in test_results
    if result["passed"]
)

total_tests = len(test_results)

all_passed = passed_tests == total_tests

print("\n========== FINAL SUMMARY ==========\n")

print("Tests passed:", passed_tests)
print("Total tests:", total_tests)

if all_passed:
    print("FINAL RESULT: PASS")
else:
    print("FINAL RESULT: REVIEW REQUIRED")


# ==========================================
# 5. SAVE TEST RESULTS
# ==========================================

output = {
    "test_name": "DOCX Evidence Rejection",
    "total_tests": total_tests,
    "passed_tests": passed_tests,
    "test_status": "PASS" if all_passed else "REVIEW_REQUIRED",
    "results": test_results
}

with open(
    "docx_evidence_rejection_result.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        output,
        file,
        indent=4,
        ensure_ascii=False
    )

print("\nResults saved to: docx_evidence_rejection_result.json")
