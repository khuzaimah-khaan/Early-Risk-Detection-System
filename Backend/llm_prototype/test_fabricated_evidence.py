
from evidence_validator import validate_evidence


# Original source document
document_text = """
[Page 1]
Section: Project Requirements

The team is waiting for further clarification.
The client has not approved the remaining requirements.
"""


# Test one: Evidence that genuinely exists
# Test two: Evidence deliberately fabricated
indicators = [
    {
        "indicator": "Valid Evidence Test",
        "evidence": [
            {
                "page": 1,
                "section": "Project Requirements",
                "excerpt": "The team is waiting for further clarification."
            }
        ]
    },
    {
        "indicator": "Fabricated Evidence Test",
        "evidence": [
            {
                "page": 1,
                "section": "Project Requirements",
                "excerpt": "The team has completed all project requirements."
            }
        ]
    }
]


print("\n========== FABRICATED EVIDENCE VALIDATION TEST ==========")

results = validate_evidence(document_text, indicators)

for result in results:
    print(f"\nIndicator: {result['indicator']}")
    print(f"Status: {result['status']}")
    print(f"Checks: {result['checks']}")


# Evaluate expected results
valid_test_passed = (
    results[0]["evidence_valid"] is True
)

fabricated_test_rejected = (
    results[1]["evidence_valid"] is False
    and results[1]["status"] == "REQUIRES_REVIEW"
)

print("\n========== TEST EVALUATION ==========")

if valid_test_passed:
    print("PASS: Genuine evidence was accepted.")
else:
    print("FAIL: Genuine evidence was not accepted.")

if fabricated_test_rejected:
    print("PASS: Fabricated evidence was rejected.")
else:
    print("FAIL: Fabricated evidence was not rejected.")

if valid_test_passed and fabricated_test_rejected:
    print("\nOVERALL RESULT: PASS")
else:
    print("\nOVERALL RESULT: FAIL")
