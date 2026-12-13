
from docx import Document
from pathlib import Path
import json


input_file = Path("complex_structure_test.docx")

if not input_file.exists():
    print("ERROR: complex_structure_test.docx not found.")
    raise SystemExit(1)

document = Document(input_file)


def validate_table_evidence(document, evidence):

    table_number = evidence.get("table")
    row_number = evidence.get("row")
    column_name = evidence.get("column")
    claimed_value = evidence.get("value")

    checks = {
        "table_exists": False,
        "row_exists": False,
        "column_exists": False,
        "value_matches": False
    }

    try:

        if not isinstance(table_number, int) or table_number < 1:
            raise ValueError("Invalid table number")

        if not isinstance(row_number, int) or row_number < 1:
            raise ValueError("Invalid row number")

        if table_number > len(document.tables):
            raise ValueError("Table does not exist")

        table = document.tables[table_number - 1]
        checks["table_exists"] = True

        headers = [
            cell.text.strip()
            for cell in table.rows[0].cells
        ]

        if row_number >= len(table.rows):
            raise ValueError("Row does not exist")

        checks["row_exists"] = True

        if column_name not in headers:
            raise ValueError("Column does not exist")

        checks["column_exists"] = True

        column_index = headers.index(column_name)

        actual_value = table.rows[row_number].cells[
            column_index
        ].text.strip()

        checks["value_matches"] = (
            actual_value == claimed_value
        )

        valid = all(checks.values())

    except (ValueError, IndexError, TypeError):
        valid = False

    return {
        "valid": valid,
        "status": "VALIDATED" if valid else "REQUIRES_REVIEW",
        "checks": checks
    }


# Five controlled test cases
test_cases = [

    {
        "name": "Valid table evidence",
        "evidence": {
            "table": 1,
            "row": 1,
            "column": "Status",
            "value": "Delayed"
        },
        "expected": "VALIDATED"
    },

    {
        "name": "Fabricated table value",
        "evidence": {
            "table": 1,
            "row": 1,
            "column": "Status",
            "value": "Completed"
        },
        "expected": "REQUIRES_REVIEW"
    },

    {
        "name": "Invalid table number",
        "evidence": {
            "table": 99,
            "row": 1,
            "column": "Status",
            "value": "Delayed"
        },
        "expected": "REQUIRES_REVIEW"
    },

    {
        "name": "Invalid row number",
        "evidence": {
            "table": 1,
            "row": 99,
            "column": "Status",
            "value": "Delayed"
        },
        "expected": "REQUIRES_REVIEW"
    },

    {
        "name": "Wrong column reference",
        "evidence": {
            "table": 1,
            "row": 1,
            "column": "Task",
            "value": "Delayed"
        },
        "expected": "REQUIRES_REVIEW"
    }
]


print("\n========== TABLE EVIDENCE VALIDATION ==========\n")

results = []

for test in test_cases:

    result = validate_table_evidence(
        document,
        test["evidence"]
    )

    passed = result["status"] == test["expected"]

    test_result = {
        "test": test["name"],
        "expected": test["expected"],
        "actual": result["status"],
        "result": "PASS" if passed else "FAIL",
        "checks": result["checks"]
    }

    results.append(test_result)

    print("Test:", test["name"])
    print("Expected:", test["expected"])
    print("Actual:", result["status"])
    print("Result:", test_result["result"])
    print("Checks:", result["checks"])
    print("-" * 60)


passed_count = sum(
    1 for result in results
    if result["result"] == "PASS"
)

output_file = Path("table_evidence_validation_result.json")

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
