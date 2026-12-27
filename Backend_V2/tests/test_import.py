import json
from datetime import date

import pytest

from app.services.metrics_import import ImportFailure, parse_project_file
from fakes import xlsx_bytes

AS_OF = date(2026, 3, 1)


def parse(name, data, **kw):
    return parse_project_file(name, data if isinstance(data, bytes) else data.encode(), as_of=AS_OF, **kw)


JIRA = """Issue key,Summary,Issue Type,Status,Priority,Due Date,Original Estimate,Inward issue link (Blocks),Inward issue link (Blocks)
A-1,Design,Story,Done,Medium,10/Jan/26,7200,,
A-2,Build,Task,In Progress,Medium,15/Feb/26,3600,A-3,
A-3,Vendor key,Task,Blocked,High,20/Feb/26,,,
A-4,Login crash,Bug,To Do,Highest,,,,
A-5,Typo,Bug,Done,Low,,,,
A-6,New export,Change Request,To Do,Medium,30/Apr/26,,,
A-7,Spec sign-off,Story,Awaiting Approval,Medium,,,,
A-1,Duplicate,Task,To Do,Low,,,,
"""


def test_jira_csv():
    r = parse("jira.csv", JIRA)
    assert r["kind"] == "task_list" and r["duplicates"] == 1 and r["records_used"] == 7
    assert r["metrics"] == {"planned_tasks": 5, "completed_tasks": 1, "in_progress_tasks": 1, "blocked_tasks": 1,
                            "pending_requirements": 1, "overdue_tasks": 2, "open_defects": 1, "resolved_defects": 1,
                            "critical_defects": 1, "requirement_changes": 1, "unresolved_dependencies": 1,
                            "estimated_effort": 3.0}
    assert "planned_progress_pct" not in r["metrics"]                    # not calculable, so not zero


def test_missing_columns_stay_unavailable():
    r = parse("t.csv", "Summary,Status\nA,Done\nB,To Do\n")
    assert "overdue_tasks" not in r["metrics"] and "open_defects" not in r["metrics"]
    assert {u["metric"] for u in r["unavailable"]} >= {"overdue_tasks", "open_defects", "unresolved_dependencies"}


MSP = """<?xml version="1.0" encoding="UTF-8"?>
<Project xmlns="http://schemas.microsoft.com/project"><Tasks>
<Task><UID>0</UID><Name>Project</Name><Summary>1</Summary></Task>
<Task><UID>1</UID><Name>Analysis</Name><Summary>0</Summary><PercentComplete>50</PercentComplete><Finish>2026-02-10T17:00:00</Finish>
<Start>2026-02-01T08:00:00</Start><Work>PT40H0M0S</Work>
<Baseline><Start>2026-02-01T08:00:00</Start><Finish>2026-02-11T17:00:00</Finish></Baseline></Task>
<Task><UID>2</UID><Name>Build</Name><Summary>0</Summary><PercentComplete>0</PercentComplete><Finish>2026-03-20T17:00:00</Finish>
<PredecessorLink><PredecessorUID>1</PredecessorUID></PredecessorLink>
<Baseline><Start>2026-02-21T08:00:00</Start><Finish>2026-03-11T17:00:00</Finish></Baseline></Task>
</Tasks></Project>"""


def test_microsoft_project_xml():
    m = parse("plan.xml", MSP)["metrics"]
    assert (m["planned_tasks"], m["overdue_tasks"], m["unresolved_dependencies"]) == (2, 1, 1)
    assert m["estimated_effort"] == 40 and m["actual_progress_pct"] == 17.9 and m["planned_progress_pct"] == 64.3       # (10 d x 100 % + 18 d x 8/18) / 28 d


def test_xlsx_task_export_with_excel_dates_and_fraction_percent():
    import io
    from datetime import datetime

    from openpyxl import load_workbook
    book = load_workbook(io.BytesIO(xlsx_bytes(
        [["ID", "Task Name", "Finish", "% Complete", "Predecessors"],
         [1, "A", datetime(2026, 2, 1), 1.0, None], [2, "B", datetime(2026, 2, 1), 0.5, "1FS+2 days"]])))
    for cell in (book.active["D2"], book.active["D3"]):
        cell.number_format = "0%"
    out = io.BytesIO()
    book.save(out)
    data = out.getvalue()
    m = parse("msp.xlsx", data)["metrics"]
    assert (m["completed_tasks"], m["in_progress_tasks"], m["overdue_tasks"]) == (1, 1, 1)


def test_metrics_table_json_and_csv():
    assert parse("m.json", json.dumps({"planned_tasks": 10, "overdue_tasks": 2}))["metrics"] == {"planned_tasks": 10, "overdue_tasks": 2}
    r = parse("m.csv", "Metric,Value\nOpen defects,4\nrequirement changes,3\n")
    assert r["metrics"] == {"open_defects": 4, "requirement_changes": 3}


def test_invalid_values_are_reported():
    r = parse("m.csv", "planned_tasks,overdue_tasks\n10,-4\n")
    assert r["metrics"] == {"planned_tasks": 10} and r["error_count"] == 1


def test_day_month_order_is_detected():
    r = parse("t.csv", "Summary,Status,Due Date\nA,To Do,13/02/2026\nB,To Do,02/03/2026\n")
    assert r["metrics"]["overdue_tasks"] == 1 and not r["warnings"]          # 2 March is after 1 March
    assert any("day-first" in w for w in parse("t.csv", "Summary,Status,Due Date\nA,To Do,02/03/2026\n")["warnings"])


def test_custom_mapping():
    r = parse("t.csv", "Work item,Where,Deadline\nA,Done,2026-01-01\nB,To Do,2026-01-01\n",
              mapping={"title": "Work item", "status": "Where", "due": "Deadline"})
    assert r["metrics"]["overdue_tasks"] == 1


@pytest.mark.parametrize("name,data", [("p.mpp", b"x"), ("p.txt", b"x"), ("p.csv", b""), ("p.csv", b"a,b\n1,2\n"),
                                       ("p.json", b"{oops"), ("p.xml", b"<Other/>"),
                                       ("p.xml", b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>')])
def test_unreadable_or_unsafe_imports(name, data):
    with pytest.raises(ImportFailure):
        parse_project_file(name, data, as_of=AS_OF)


def test_preview_does_not_save(client, project):
    pid = project["id"]
    r = client.post(f"/api/v1/projects/{pid}/metrics/import/preview", files={"file": ("jira.csv", JIRA.encode())})
    assert r.status_code == 200 and r.json()["metrics"]["planned_tasks"] == 5
    assert client.get(f"/api/v1/projects/{pid}/metrics").json()["snapshots"] == []
