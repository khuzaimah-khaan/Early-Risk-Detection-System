
from evidence_validator import validate_evidence


# Original document
document_text = """
[Page 1]
Section: Project Requirements

The team is waiting for further clarification.

[Page 2]
Section: Project Schedule

Database integration is planned for Week 4.
"""


# Three deliberately incorrect references
indicators = [
    {
        "indicator": "Invalid Page Number Test",
        "evidence": [
            {
                "page": 5,
                "section": "Project Requirements",
                "excerpt": "The team is waiting for further clarification."
            }
        ]
    },
    {
        "indicator": "Invalid Section Name Test",
        "evidence": [
            {
                "page": 1,
                "section": "Budget",
                "excerpt": "The team is waiting for further clarification."
            }
        ]
    },
    {
        "indicator": "Incorrect Page Location Test",
        "evidence": [
            {
                "page": 2,
                "section": "Project Schedule",
                "excerpt": "The team is waiting for further clarification."
            }
        ]
    }
]


print("\n========== INVALID REFERENCES TEST ==========")

results = validate_evidence(document_text, indicators)

for result in results:
    print(f"\nIndicator: {result['indicator']}")
    print(f"Status: {result['status']}")
    print(f"Checks: {result['checks']}")


print("\n========== TEST EVALUATION ==========")

all_rejected = all(
    result["status"] == "REQUIRES_REVIEW"
    for result in results
)

if all_rejected:
    print("PASS: All invalid references were rejected.")
else:
    print("FAIL: One or more invalid references were accepted.")

if all_rejected:
    print("\nOVERALL RESULT: PASS")
else:
    print("\nOVERALL RESULT: FAIL")
