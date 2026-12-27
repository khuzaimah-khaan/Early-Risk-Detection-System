import json

import pytest

from fakes import STATUS_REPORT, docx_bytes, pdf_bytes, xlsx_bytes


def upload(client, pid, name, data, **form):
    return client.post(f"/api/v1/projects/{pid}/documents", files=[("files", (name, data))], data=form)


def assess(client, pid):
    started = client.post(f"/api/v1/projects/{pid}/assessments", json={})
    assert started.status_code == 202, started.text
    return client.get(f"/api/v1/assessments/{started.json()['id']}").json()


# ------------------------------------------------------------------ health / projects
def test_health_reports_database_and_gemini(client):
    assert client.get("/api/v1/health").json() == {"status": "healthy", "database": "connected", "gemini_configured": False}


def test_project_create_list_get_update(client, project):
    assert client.get("/api/v1/projects").json()[0]["name"] == "Portal"
    assert client.get(f"/api/v1/projects/{project['id']}").json()["methodology"] == "Agile"
    assert client.put(f"/api/v1/projects/{project['id']}", json={"phase": "Testing"}).json()["phase"] == "Testing"


@pytest.mark.parametrize("payload", [{}, {"name": ""}, {"name": "   "}, {"name": "x" * 201}, {"name": "a", "bogus": 1}])
def test_invalid_project_payload(client, payload):
    r = client.post("/api/v1/projects", json=payload)
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)


@pytest.mark.parametrize("path", ["/api/v1/projects/999", "/api/v1/projects/abc", "/api/v1/documents/999",
                                  "/api/v1/assessments/999", "/api/v1/risks/999", "/api/v1/risks/99999999999"])
def test_invalid_ids_give_404(client, path):
    assert client.get(path).status_code == 404


def test_cors_allows_the_frontend_origin(client):
    r = client.options("/api/v1/projects", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "http://localhost:5173"
    other = client.options("/api/v1/projects", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in other.headers


# ------------------------------------------------------------------ uploads and parsing
def test_pdf_pages_are_preserved(client, project):
    r = upload(client, project["id"], "status.pdf", pdf_bytes(STATUS_REPORT), category="Project plan")
    assert r.status_code == 201
    item = r.json()["items"][0]
    assert item["status"] == "PARSED" and item["pages"] == 2 and item["category"] == "Project plan"
    chunks = client.get(f"/api/v1/documents/{item['id']}").json()["chunks"]
    assert [c["location"] for c in chunks] == ["Page 1", "Page 2"]


def test_docx_paragraphs_tables_merged_and_nested(client, project):
    def build(d):
        d.add_heading("1. Schedule", level=1)
        d.add_paragraph("Integration is delayed by one week.")
        t = d.add_table(rows=2, cols=2)
        t.cell(0, 0).merge(t.cell(0, 1)).text = "Merged heading"
        t.cell(1, 0).text = "Outer cell"
        inner = t.cell(1, 1).add_table(rows=1, cols=1)
        inner.cell(0, 0).text = "Nested value"
    did = upload(client, project["id"], "a.docx", docx_bytes(build)).json()["items"][0]["id"]
    chunks = {c["chunk_id"]: c for c in client.get(f"/api/v1/documents/{did}").json()["chunks"]}
    assert chunks["para2"]["section"] == "1. Schedule"
    assert chunks["t1r1"]["text"] == "Merged heading"             # merged cells are not repeated
    assert any(c["text"] == "Nested value" and "nested table" in c["location"] for c in chunks.values())


def test_xlsx_keeps_sheet_row_and_cell_references(client, project):
    did = upload(client, project["id"], "plan.xlsx", xlsx_bytes([["Task", "Status"], ["API", "Delayed"]])).json()["items"][0]["id"]
    row = client.get(f"/api/v1/documents/{did}").json()["chunks"][1]
    assert row["text"] == "Task: API | Status: Delayed"
    assert row["location"] == "Sheet 'Tasks', row 2 (cells A2, B2)"


def test_empty_pdf_is_marked_no_text(client, project):
    item = upload(client, project["id"], "blank.pdf", pdf_bytes([""])).json()["items"][0]
    assert item["status"] == "NO_TEXT" and "OCR" in item["error"]


@pytest.mark.parametrize("name,data,code", [("notes.txt", b"hello", 400), ("a.pdf", b"", 400), ("a.pdf", b"not a pdf", 400),
                                            ("a.docx", b"PK\x03\x04junk", 400), ("big.pdf", b"%PDF" + b"0" * 1_100_000, 413)])
def test_bad_files_are_rejected(client, project, name, data, code):
    assert upload(client, project["id"], name, data).status_code == code
    assert client.get(f"/api/v1/projects/{project['id']}/documents").json() == []


def test_path_traversal_name_stays_inside_upload_folder(client, project):
    from app.core.config import upload_dir
    r = upload(client, project["id"], "../../escape.docx", docx_bytes(lambda d: d.add_paragraph("hello there")))
    assert r.json()["items"][0]["file_name"] == "escape.docx"
    assert not (upload_dir().parent / "escape.docx").exists() and len(list((upload_dir() / project["id"]).glob("*escape.docx"))) >= 1


def test_duplicate_upload_is_refused(client, project):
    data = pdf_bytes(["Some project text here."])
    assert upload(client, project["id"], "a.pdf", data).status_code == 201
    assert upload(client, project["id"], "a.pdf", data).status_code == 409


def test_legacy_routes_still_work_and_hide_server_paths(client, project):
    r = client.post(f"/documents/upload/{project['id']}", files={"file": ("a.pdf", pdf_bytes(["Legacy upload text here."]))})
    did = r.json()["document_id"]
    assert "file_path" not in client.get(f"/documents/{did}").json()
    v = client.post(f"/documents/{did}/validate-evidence", json={"evidence_text": "Legacy upload text"}).json()
    assert v["is_valid"] and v["source_page"] == 1


# ------------------------------------------------------------------ extraction and evidence validation
def test_extraction_without_key_is_reported(client, project):
    did = upload(client, project["id"], "s.pdf", pdf_bytes(STATUS_REPORT)).json()["items"][0]["id"]
    assert client.post(f"/api/v1/documents/{did}/extract").status_code == 503


def test_extraction_validates_and_locates_evidence(client, project, use_gemini):
    fake = use_gemini()
    did = upload(client, project["id"], "s.pdf", pdf_bytes(STATUS_REPORT)).json()["items"][0]["id"]
    out = client.post(f"/api/v1/documents/{did}/extract").json()
    assert [i["evidence_status"] for i in out["indicators"]] == ["VALIDATED"] * 4
    by_type = {(i["type"], i["assertion"]): i for i in out["indicators"]}
    assert by_type[("testing_gap_reported", "observed")]["source_location"] == "Page 2"
    assert "Never give likelihood" in fake.prompts[0]


@pytest.mark.parametrize("change,reason", [
    ({"evidence_excerpt": "All requirements were approved last week."}, "EXCERPT_NOT_FOUND"),
    ({"chunk_id": "p9"}, "UNKNOWN_LOCATION"),
    ({"chunk_id": "p2"}, "WRONG_LOCATION"),
    ({"document_id": "4242"}, "UNKNOWN_DOCUMENT"),
    ({"evidence_excerpt": "approval"}, "EXCERPT_TOO_SHORT"),
    ({"type": "team_size", "value": 40}, "VALUE_NOT_IN_EXCERPT"),
])
def test_unsupported_evidence_is_rejected_and_never_assessed(client, project, use_gemini, change, reason):
    from fakes import replay_responder

    def tampered(prompt):
        item = json.loads(replay_responder(prompt))["indicators"][0]
        return json.dumps({"indicators": [{**item, **change}]})

    use_gemini(tampered)
    upload(client, project["id"], "s.pdf", pdf_bytes(STATUS_REPORT))
    run = assess(client, project["id"])
    assert run["findings"] == [] and run["status"] == "REQUIRES_REVIEW"
    did = client.get(f"/api/v1/projects/{project['id']}/documents").json()[0]["id"]
    stored = client.get(f"/api/v1/documents/{did}/indicators").json()["indicators"][0]
    assert stored["evidence_status"] == "REJECTED" and stored["rejection_reason"].startswith(reason)
    assert stored["source_location"] is None and run["excluded_indicators"]


def test_docx_table_evidence_is_accepted(client, project, use_gemini):
    def build(d):
        t = d.add_table(rows=1, cols=2)
        t.cell(0, 0).text = "Note"
        t.cell(0, 1).text = "Nobody has been assigned to perform system testing."
    use_gemini()
    upload(client, project["id"], "t.docx", docx_bytes(build))
    run = assess(client, project["id"])
    assert run["findings"][0]["evidence"][0]["source_location"] == "Table 1, row 1"


def test_document_with_no_risks_gives_no_findings(client, project, use_gemini):
    use_gemini()
    upload(client, project["id"], "ok.pdf", pdf_bytes(["All milestones were met and every requirement is approved."]))
    run = assess(client, project["id"])
    assert run["findings"] == [] and run["status"] == "COMPLETED"


@pytest.mark.parametrize("assertion,expected", [("uncertain", "requires_review"), ("negated", None), ("hypothetical", None)])
def test_ambiguous_negated_and_hypothetical_statements(client, project, use_gemini, assertion, expected):
    from fakes import replay_responder

    def responder(prompt):
        item = json.loads(replay_responder(prompt))["indicators"][0]
        return json.dumps({"indicators": [{**item, "assertion": assertion}]})

    use_gemini(responder)
    upload(client, project["id"], "s.pdf", pdf_bytes(STATUS_REPORT))
    findings = assess(client, project["id"])["findings"]
    assert (findings[0]["assessment_status"] if findings else None) == expected


def test_contradictory_statements_are_flagged(client, project, use_gemini):
    from fakes import replay_responder

    def responder(prompt):
        item = json.loads(replay_responder(prompt))["indicators"][0]
        return json.dumps({"indicators": [item, {**item, "assertion": "negated"}]})

    use_gemini(responder)
    upload(client, project["id"], "s.pdf", pdf_bytes(STATUS_REPORT))
    finding = assess(client, project["id"])["findings"][0]
    assert any("Contradictory" in r for r in finding["review_reasons"]) and finding["score"] is None


@pytest.mark.parametrize("bad", ["not json", '{"wrong": []}', '{"indicators": 5}', "", RuntimeError("quota exceeded SECRET")])
def test_model_failures_do_not_invent_results_or_leak_details(client, project, use_gemini, bad):
    use_gemini(lambda prompt: bad)
    did = upload(client, project["id"], "s.pdf", pdf_bytes(STATUS_REPORT)).json()["items"][0]["id"]
    r = client.post(f"/api/v1/documents/{did}/extract")
    assert r.status_code == 502 and "SECRET" not in r.text
    run = assess(client, project["id"])
    assert run["status"] == "FAILED" and run["findings"] == [] and "Nothing could be assessed" in run["error"]


def test_schema_invalid_items_are_discarded(client, project, use_gemini):
    from fakes import replay_responder

    def responder(prompt):
        item = json.loads(replay_responder(prompt))["indicators"][0]
        return json.dumps({"indicators": [{**item, "extraction_confidence": 7}, {**item, "type": "invented_type"}, item]})

    use_gemini(responder)
    did = upload(client, project["id"], "s.pdf", pdf_bytes(STATUS_REPORT)).json()["items"][0]["id"]
    assert len(client.post(f"/api/v1/documents/{did}/extract").json()["indicators"]) == 1


# ------------------------------------------------------------------ metrics
def test_manual_metrics_keep_missing_values_missing(client, project):
    r = client.post(f"/api/v1/projects/{project['id']}/metrics",
                    json={"planned_tasks": 20, "overdue_tasks": "", "requirements_changes": 4, "project_notes": "rough"})
    assert r.status_code == 201
    assert set(r.json()["metrics"]) == {"planned_tasks", "requirement_changes"}
    assert r.json()["context"]["project_notes"] == "rough"


@pytest.mark.parametrize("payload", [{"planned_tasks": -1}, {"planned_tasks": "many"}, {"actual_progress_pct": 200},
                                     {"nonsense": 1}, {}])
def test_invalid_metrics(client, project, payload):
    assert client.post(f"/api/v1/projects/{project['id']}/metrics", json=payload).status_code == 422


def test_wrong_snapshot_can_be_removed(client, project):
    pid = project["id"]
    snap = client.post(f"/api/v1/projects/{pid}/metrics", json={"planned_tasks": 5}).json()["snapshots"][0]["id"]
    assert client.delete(f"/api/v1/projects/{pid}/metrics/{snap}").json()["metrics"] == {}


# ------------------------------------------------------------------ assessment, review, report
def test_assessment_needs_some_input(client, project):
    assert client.post(f"/api/v1/projects/{project['id']}/assessments", json={}).status_code == 422
    assert client.get(f"/api/v1/projects/{project['id']}/assessments/latest").json() is None


def test_backend_calls_the_risk_engine(client, project, monkeypatch):
    from app.services import assessment_service
    calls, real = [], assessment_service.assess
    monkeypatch.setattr(assessment_service, "assess", lambda data: calls.append(data) or real(data))
    client.post(f"/api/v1/projects/{project['id']}/metrics", json={"planned_tasks": 20, "overdue_tasks": 6})
    run = assess(client, project["id"])
    assert calls[0]["project_metrics"]["overdue_tasks"]["source"] == "Manual entry"
    assert run["findings"][0]["risk_id"] == "R09" and run["versions"]["scoring_rules"] == "sr-0.1.0-proposed"


def test_engine_crash_marks_run_failed(client, project, monkeypatch):
    from app.services import assessment_service
    monkeypatch.setattr(assessment_service, "assess", lambda data: 1 / 0)
    client.post(f"/api/v1/projects/{project['id']}/metrics", json={"planned_tasks": 20, "overdue_tasks": 6})
    run = assess(client, project["id"])
    assert run["status"] == "FAILED" and "ZeroDivision" not in json.dumps(run)


def test_new_runs_do_not_overwrite_history_and_reviews_are_kept(client, project):
    pid = project["id"]
    client.post(f"/api/v1/projects/{pid}/metrics", json={"planned_tasks": 20, "overdue_tasks": 6})
    first = assess(client, pid)
    rid = first["findings"][0]["id"]
    r = client.post(f"/api/v1/risks/{rid}/review", json={"review_status": "More information requested", "reviewer_note": "which tasks?"})
    assert r.json()["review_status"] == "NEEDS_MORE_INFORMATION"
    r = client.post(f"/api/v1/risks/{rid}/review", json={"review_status": "Confirmed", "reviewer_note": "checked"}).json()
    assert [(e["previous_status"], e["new_status"]) for e in r["review_history"]] == [
        ("PENDING_REVIEW", "NEEDS_MORE_INFORMATION"), ("NEEDS_MORE_INFORMATION", "CONFIRMED")]
    second = assess(client, pid)
    assert second["id"] != first["id"] and second["findings"][0]["status"] == "Pending review"
    assert client.get(f"/api/v1/assessments/{first['id']}/risks").json()[0]["status"] == "Confirmed"
    assert len(client.get(f"/api/v1/projects/{pid}/assessments").json()) == 2
    assert client.delete(f"/projects/{pid}").status_code == 409


def test_reviewer_can_rate_an_unscored_risk(client, project, use_gemini):
    use_gemini()
    upload(client, project["id"], "s.pdf", pdf_bytes(STATUS_REPORT))
    finding = next(f for f in assess(client, project["id"])["findings"] if f["risk_id"] == "R11")
    assert finding["level"] == "Not assessed"
    url = f"/api/v1/risks/{finding['id']}/review"
    assert client.post(url, json={"review_status": "Confirmed", "likelihood": 4}).status_code == 422
    assert client.post(url, json={"review_status": "Confirmed", "likelihood": 9, "impact": 1}).status_code == 422
    assert client.post(url, json={"review_status": "maybe"}).status_code == 422
    r = client.post(url, json={"review_status": "Confirmed", "likelihood": 4, "impact": 3}).json()
    assert (r["score"], r["level"]) == (12, "High")
    assert r["review_history"][0]["previous_scores"]["score"] is None


def test_report_and_dashboard_come_from_stored_results(client, project):
    pid = project["id"]
    assert client.get(f"/api/v1/projects/{pid}/report").status_code == 404
    assert client.get("/api/v1/dashboard").json()["latest_findings"] == 0
    client.post(f"/api/v1/projects/{pid}/metrics", json={"planned_tasks": 20, "overdue_tasks": 6, "critical_defects": 1})
    assess(client, pid)
    report = client.get(f"/api/v1/projects/{pid}/report").json()
    assert report["by_level"] == {"Critical": 1, "Medium": 1} and report["inputs"]["metrics"]["overdue_tasks"]["value"] == 6
    d = client.get("/api/v1/dashboard").json()
    assert (d["latest_findings"], d["awaiting_review"], d["evidence_validity_pct"]) == (2, 2, None)


# ------------------------------------------------------------------ end to end (network call replayed)
def test_end_to_end_document_and_metrics_to_reviewed_report(client, project, use_gemini):
    use_gemini()
    pid = project["id"]
    assert upload(client, pid, "status.pdf", pdf_bytes(STATUS_REPORT)).status_code == 201
    csv = b"Issue key,Summary,Issue Type,Status,Due Date\nA-1,Build API,Task,In Progress,2026-01-10\nA-2,UI,Task,Done,2026-02-01\n"
    r = client.post(f"/api/v1/projects/{pid}/metrics/import", files={"file": ("jira.csv", csv)}, data={"as_of": "2026-03-01"})
    assert r.status_code == 201 and r.json()["imported"]["overdue_tasks"] == 1
    run = assess(client, pid)
    delay = next(f for f in run["findings"] if f["risk_id"] == "R09")
    assert delay["source_label"] == "Combined" and delay["score"] == 20 and delay["sei_attribute"] == "Schedule"
    assert {e["source_type"] for e in delay["evidence"]} == {"metric", "document"}
    client.post(f"/api/v1/risks/{delay['id']}/review", json={"review_status": "Confirmed", "reviewer_note": "agreed"})
    report = client.get(f"/api/v1/projects/{pid}/report").json()
    assert report["by_review_status"]["Confirmed"] == 1
