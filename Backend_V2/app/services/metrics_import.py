"""Import project data from CSV, XLSX, JSON or Microsoft Project XML into the canonical metrics.

Two shapes are understood: a list of tasks/issues (Jira CSV export, Microsoft Project export) and a
small table of already-calculated metrics.  A metric that cannot be calculated is reported as
unavailable and is NOT set to zero.  Nothing here assesses risk.
"""
import csv
import io
import json
import re
from datetime import date, datetime

from defusedxml import ElementTree as SafeXML
from openpyxl import load_workbook
from risk_engine.schemas import METRIC_FIELDS, AssessmentInputError, check_metric

MAX_RECORDS = 20_000

TASK_ALIASES = {
    "id": ["issue key", "key", "task id", "id", "unique id", "uid", "issue id"],
    "title": ["summary", "task name", "name", "title"],
    "status": ["status", "state"],
    "type": ["issue type", "type", "tracker", "work item type"],
    "priority": ["priority", "severity"],
    "due": ["due date", "finish", "finish date", "end date", "due", "planned finish"],
    "start": ["start", "start date"],
    "percent": ["% complete", "percent complete", "percentcomplete", "% work complete"],
    "predecessors": ["predecessors", "predecessor"],
    "blockers": ["inward issue link (blocks)", "blocked by", "is blocked by", "depends on"],
    "baseline_start": ["baseline start", "baseline_start"],
    "baseline_finish": ["baseline finish", "baseline_finish"],
    "estimate": ["original estimate", "estimated hours", "work", "estimate (hours)"],
    "spent": ["time spent", "actual hours", "actual work"],
    "summary_flag": ["summary task", "is summary"],
    "milestone": ["milestone"],
    "resources": ["resource names", "assignee"],
}

STATUS_WORDS = {
    "done": [
        "done", "closed", "resolved", "complete", "completed",
        "released", "deployed / published"
    ],
    "in_progress": [
        "in progress", "in review", "in development", "testing",
        "in testing", "qa", "doing", "active", "code review"
    ],
    "blocked": [
        "blocked", "on hold", "impediment"
    ],
    "pending_approval": [
        "pending approval", "awaiting approval",
        "waiting for approval", "pending client approval"
    ],
    "todo": [
        "to do", "todo", "open", "backlog", "new",
        "not started", "selected for development", "reopened",
        "ready for development", "not in planning"
    ],
}

DEFECT_TYPES = {"bug", "defect"}
CHANGE_TYPES = {"change request", "change"}
CRITICAL_PRIORITIES = {"highest", "critical", "blocker", "urgent", "p0", "p1"}
METRIC_ALIASES = {"requirements_changes": "requirement_changes"}


class ImportFailure(ValueError):
    pass


def _norm(text) -> str:
    return re.sub(r"\s+", " ", str(text).strip().lower().replace("_", " "))


def _metric_name(header) -> str | None:
    key = _norm(header)
    for name, (label, _) in METRIC_FIELDS.items():
        if key in (_norm(name), _norm(label)):
            return name
    return METRIC_ALIASES.get(key.replace(" ", "_"))


# ---------------------------------------------------------------- reading files
def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _records_from_rows(rows: list[list]) -> tuple[list[str], list[dict]]:
    """First non-empty row = header.  Repeated headers (Jira link columns) are combined."""
    rows = [r for r in rows if any(c not in (None, "") for c in r)]
    if not rows:
        raise ImportFailure("The file contains no data.")
    header = [str(h).strip() if h is not None else "" for h in rows[0]]
    records = []
    for row in rows[1:]:
        record: dict = {}
        for name, value in zip(header, row):
            if not name or value in (None, ""):
                continue
            record[name] = f"{record[name]};{value}" if name in record else value
        records.append(record)
    return list(dict.fromkeys(h for h in header if h)), records


def _cell_value(cell):
    """Excel stores 50 % as 0.5 with a percent format; keep the meaning the user sees."""
    value = cell.value
    if isinstance(value, (int, float)) and not isinstance(value, bool) and "%" in (cell.number_format or ""):
        return f"{value * 100:g}%"
    return value


def _read_table(name: str, data: bytes):
    lower = name.lower()
    if lower.endswith(".csv"):
        text = _decode(data)
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
            dialect.doublequote = True
        return "CSV", _records_from_rows(list(csv.reader(io.StringIO(text), dialect)))
    if lower.endswith(".xlsx"):
        try:
            book = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        except Exception as error:
            raise ImportFailure("The XLSX file could not be read.") from error
        for sheet in book.worksheets:
            rows = []
            for row in sheet.iter_rows():
                rows.append([_cell_value(c) for c in row])
                if len(rows) > MAX_RECORDS + 1:
                    raise ImportFailure(f"More than {MAX_RECORDS} rows.")
            if any(any(c is not None for c in r) for r in rows):
                return f"XLSX sheet '{sheet.title}'", _records_from_rows(rows)
        raise ImportFailure("The workbook has no data.")
    if lower.endswith(".json"):
        try:
            doc = json.loads(_decode(data))
        except (ValueError, RecursionError) as error:
            raise ImportFailure("The file is not valid JSON.") from error
        if isinstance(doc, dict):
            doc = doc.get("tasks") or doc.get("issues") or doc.get("project_metrics") or doc.get("metrics") or doc
        if isinstance(doc, dict):
            doc = [doc]
        if not isinstance(doc, list) or not doc or not all(isinstance(r, dict) for r in doc):
            raise ImportFailure("JSON must be a metrics object or a list of task objects.")
        records = [{k: v for k, v in r.items() if v not in (None, "")} for r in doc]
        return "JSON", (list(dict.fromkeys(k for r in doc for k in r)), records)
    if lower.endswith(".mpp"):
        raise ImportFailure("Native .mpp files are not supported. In Microsoft Project use File > Save As > XML, Excel or CSV.")
    raise ImportFailure("Supported import files: .csv, .xlsx, .json and Microsoft Project .xml")


def _read_msproject_xml(data: bytes):
    try:
        root = SafeXML.fromstring(data)
    except Exception as error:
        raise ImportFailure("The XML file is not valid or uses forbidden constructs.") from error
    ns = {"p": "http://schemas.microsoft.com/project"}
    if not root.tag.startswith("{http://schemas.microsoft.com/project}"):
        raise ImportFailure("Only Microsoft Project XML is supported.")
    get = lambda node, path: (node.findtext(path, default="", namespaces=ns) or "").strip()
    resources = {get(r, "p:UID"): get(r, "p:Name") for r in root.findall("p:Resources/p:Resource", ns)}
    assigned: dict = {}
    for a in root.findall("p:Assignments/p:Assignment", ns):
        if resources.get(get(a, "p:ResourceUID")):
            assigned.setdefault(get(a, "p:TaskUID"), []).append(resources[get(a, "p:ResourceUID")])
    records = []
    for task in root.findall("p:Tasks/p:Task", ns):
        uid = get(task, "p:UID")
        if uid == "0" or get(task, "p:IsNull") == "1":
            continue
        record = {
            "UID": uid, "Task Name": get(task, "p:Name"), "% Complete": get(task, "p:PercentComplete"),
            "Start": get(task, "p:Start"), "Finish": get(task, "p:Finish"),
            "Baseline Start": get(task, "p:Baseline/p:Start"), "Baseline Finish": get(task, "p:Baseline/p:Finish"),
            "Work": get(task, "p:Work"), "Actual Work": get(task, "p:ActualWork"),
            "Summary task": get(task, "p:Summary"), "Milestone": get(task, "p:Milestone"),
            "Predecessors": ";".join(get(l, "p:PredecessorUID") for l in task.findall("p:PredecessorLink", ns)),
            "Resource Names": ";".join(assigned.get(uid, [])),
        }
        records.append({k: v for k, v in record.items() if v})
    columns = list(dict.fromkeys(k for r in records for k in r))
    return "Microsoft Project XML", (columns, records)


# ---------------------------------------------------------------- values
def _number(value) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*%?\s*", str(value))
    return float(match.group(1)) if match else None


def _hours(value, jira_seconds: bool) -> float | None:
    iso = re.fullmatch(r"PT(\d+)H(\d+)M(\d+)S", str(value).strip())
    if iso:
        return int(iso.group(1)) + int(iso.group(2)) / 60
    number = _number(str(value).lower().replace("hrs", "").replace("h", ""))
    return None if number is None else (number / 3600 if jira_seconds else number)


def _date_order(values: list[str], default: str) -> tuple[str, bool]:
    """Decide dd/mm vs mm/dd for a whole column; return (order, ambiguous)."""
    pairs = [m.groups() for v in values if (m := re.search(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-]\d{2,4}", str(v)))]
    if any(int(a) > 12 for a, _ in pairs):
        return "dmy", False
    if any(int(b) > 12 for _, b in pairs):
        return "mdy", False
    return default, bool(pairs)


def parse_date(value, order: str = "dmy") -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    text = re.sub(r"^(mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+", "", text, flags=re.I)
    if re.match(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None
    token = re.match(r"\d{1,2}[/ .-](?:\d{1,2}|[A-Za-z]{3,9})[/ .-]\d{2,4}", text)
    if not token:
        return None
    token = re.sub(r"[ .-]", "/", token.group(0))
    first = ["%d/%m/%y", "%d/%m/%Y"] if order == "dmy" else ["%m/%d/%y", "%m/%d/%Y"]
    for fmt in first + ["%d/%b/%y", "%d/%b/%Y", "%d/%B/%Y"]:
        try:
            return datetime.strptime(token, fmt).date()
        except ValueError:
            continue
    return None


def _status(value) -> str:
    key = _norm(value)
    return next((name for name, words in STATUS_WORDS.items() if key in words), "unknown")


def _yes(value) -> bool:
    return _norm(value) in ("yes", "true", "1")


def _split(value) -> list[str]:
    return [p.strip() for p in re.split(r"[;,]", str(value or "")) if p.strip()]


# ---------------------------------------------------------------- task list -> metrics
def _from_tasks(records, mapping, as_of: date, date_order: str, result: dict) -> None:
    errors, warnings = result["errors"], result["warnings"]
    orders = {}
    for field in ("due", "start", "baseline_start", "baseline_finish"):
        if field in mapping:
            orders[field], ambiguous = _date_order([r.get(mapping[field], "") for r in records], date_order)
            if ambiguous:
                warnings.append(f"Dates in '{mapping[field]}' could be day-first or month-first; read as {orders[field]}.")
    jira_seconds = "estimate" in mapping and _norm(mapping["estimate"]) == "original estimate"

    tasks, seen = [], set()
    for number, record in enumerate(records, start=2):
        value = lambda f: record.get(mapping[f]) if f in mapping else None
        title, ident = str(value("title") or "").strip(), str(value("id") or "").strip()
        if not title and not ident:
            errors.append({"row": number, "message": "No task id or title; row skipped."})
            continue
        ident = ident or f"row-{number}"
        if ident in seen:
            result["duplicates"] += 1
            errors.append({"row": number, "message": f"Duplicate id '{ident}'; row skipped."})
            continue
        seen.add(ident)
        if _yes(value("summary_flag")):
            continue
        task = {"id": ident, "title": title, "type": _norm(value("type") or ""), "priority": _norm(value("priority") or ""),
                "percent": None, "status": None, "predecessors": [], "blockers": _split(value("blockers"))}
        task["predecessors"] = [m.group(1) for p in _split(value("predecessors")) if (m := re.match(r"([A-Za-z]*-?\d+)", p))]
        for field in orders:
            raw = value(field)
            task[field] = parse_date(raw, orders[field]) if raw not in (None, "") else None
            if raw not in (None, "") and task[field] is None and _norm(raw) != "na":
                errors.append({"row": number, "message": f"Unreadable date '{raw}' in '{mapping[field]}'."})
        if value("percent") is not None:
            pct = _number(value("percent"))
            if pct is None or not 0 <= pct <= 100:
                errors.append({"row": number, "message": f"Percent complete '{value('percent')}' is not between 0 and 100."})
            else:
                task["percent"] = pct
        if value("status") is not None:
            task["status"] = _status(value("status"))
            if task["status"] == "unknown":
                warnings.append(f"Unrecognised status '{value('status')}' counted as not done.")
        elif task["percent"] is not None:
            task["status"] = "done" if task["percent"] >= 100 else ("in_progress" if task["percent"] > 0 else "todo")
        task["estimate"] = _hours(value("estimate"), jira_seconds) if value("estimate") is not None else None
        task["spent"] = _hours(value("spent"), jira_seconds) if value("spent") is not None else None
        task["resources"] = _split(value("resources"))
        tasks.append(task)

    given = [t["percent"] for t in tasks if t["percent"] is not None]
    if given and 0 < max(given) <= 1:
        warnings.append("Every percent-complete value is 1 or less. They were read as percentages (1 = 1 %). "
                        "If they are fractions, format the column as a percentage and import again.")
    result["records_used"] = len(tasks)
    result["sample"] = [{k: (v.isoformat() if isinstance(v, date) else v) for k, v in t.items()} for t in tasks[:5]]
    if not tasks:
        raise ImportFailure("No usable task rows were found.")
    metrics, unavailable = result["metrics"], result["unavailable"]

    def missing(name, reason):
        unavailable.append({"metric": name, "reason": reason})

    defects = [t for t in tasks if t["type"] in DEFECT_TYPES]
    changes = [t for t in tasks if t["type"] in CHANGE_TYPES]
    work = [t for t in tasks if t["type"] not in DEFECT_TYPES]
    has_status = any(t["status"] for t in work)
    metrics["planned_tasks"] = len(work)
    if has_status:
        metrics["completed_tasks"] = sum(t["status"] == "done" for t in work)
        metrics["in_progress_tasks"] = sum(t["status"] == "in_progress" for t in work)
    else:
        missing("completed_tasks", "No status or percent-complete column.")
    if "status" in mapping:
        metrics["blocked_tasks"] = sum(t["status"] == "blocked" for t in work)
        if pending := sum(t["status"] == "pending_approval" for t in tasks):
            metrics["pending_requirements"] = pending
    else:
        missing("blocked_tasks", "No status column.")
    if has_status and "due" in mapping and any(t.get("due") for t in work):
        metrics["overdue_tasks"] = sum(t["status"] != "done" and t.get("due") is not None and t["due"] < as_of for t in work)
        if undated := sum(t.get("due") is None and t["status"] != "done" for t in work):
            warnings.append(f"{undated} open task(s) have no due date and cannot be counted as overdue.")
    else:
        missing("overdue_tasks", "Needs both a status and a due/finish date.")
    if defects:
        metrics["open_defects"] = sum(t["status"] != "done" for t in defects)
        metrics["resolved_defects"] = sum(t["status"] == "done" for t in defects)
        if "priority" in mapping:
            metrics["critical_defects"] = sum(t["status"] != "done" and t["priority"] in CRITICAL_PRIORITIES for t in defects)
    else:
        missing("open_defects", "The file has no rows of type Bug/Defect.")
    if changes:
        metrics["requirement_changes"] = len(changes)

    if "predecessors" in mapping or "blockers" in mapping:
        index = {t["id"]: t for t in tasks}
        unknown, held = set(), 0
        for t in work:
            if t["status"] == "done":
                continue
            unknown.update(r for r in t["blockers"] + t["predecessors"] if r not in index)
            by_blocker = any(index[r]["status"] != "done" for r in t["blockers"] if r in index)
            late = any(p["status"] != "done" and (p["status"] == "blocked" or (p.get("due") and p["due"] < as_of))
                       for r in t["predecessors"] if (p := index.get(r)))
            held += bool(by_blocker or late)
        metrics["unresolved_dependencies"] = held
        if unknown:
            warnings.append(f"Dependencies on items not in this file were ignored: {', '.join(sorted(unknown)[:10])}.")
    else:
        missing("unresolved_dependencies", "No predecessor or blocker column.")

    based = [t for t in work if t.get("baseline_start") and t.get("baseline_finish") and t["percent"] is not None]
    if based:
        weights = [max((t["baseline_finish"] - t["baseline_start"]).days, 1) for t in based]
        planned = [min(max((as_of - t["baseline_start"]).days / w, 0), 1) for t, w in zip(based, weights)]
        metrics["planned_progress_pct"] = round(100 * sum(p * w for p, w in zip(planned, weights)) / sum(weights), 1)
        metrics["actual_progress_pct"] = round(sum(t["percent"] * w for t, w in zip(based, weights)) / sum(weights), 1)
    else:
        missing("planned_progress_pct", "Needs baseline start, baseline finish and percent complete.")
    for field, name in (("estimate", "estimated_effort"), ("spent", "actual_effort")):
        hours = [t[field] for t in tasks if t[field] is not None]
        if hours:
            metrics[name] = round(sum(hours), 2)
    starts, ends = [t["start"] for t in tasks if t.get("start")], [t["due"] for t in tasks if t.get("due")]
    result["context"] = {k: v for k, v in {
        "project_start": min(starts).isoformat() if starts else None,
        "planned_completion": max(ends).isoformat() if ends else None,
        "resources_named": len({r for t in tasks for r in t["resources"]}) or None,
        "milestones": sum(_yes(r.get(mapping.get("milestone"))) for r in records) if "milestone" in mapping else None,
    }.items() if v is not None}


def _from_metric_table(columns, records, mapping, result) -> None:
    pairs = {_norm(c): c for c in columns}
    if "metric" in pairs and "value" in pairs:            # two-column "Metric, Value" layout
        records = [{str(r.get(pairs["metric"], "")): r.get(pairs["value"]) for r in records}]
        mapping = {n: c for c in records[0] if (n := _metric_name(c))}
        result["mapping"] = mapping
    if len(records) != 1:
        raise ImportFailure("A metrics table must contain exactly one data row (or use Metric and Value columns).")
    for name, column in mapping.items():
        raw = records[0].get(column)
        if raw in (None, ""):
            result["unavailable"].append({"metric": name, "reason": "Empty cell."})
            continue
        number = _number(raw)
        try:
            result["metrics"][name] = check_metric(name, raw if number is None else number)
        except AssessmentInputError as error:
            result["errors"].append({"row": 2, "message": str(error)})
    result["records_used"] = 1


def parse_project_file(name: str, data: bytes, *, as_of: date, date_order: str = "dmy",
                       mapping: dict | None = None) -> dict:
    """Preview of an import.  Raises :class:`ImportFailure` when nothing usable can be read."""
    fmt, (columns, records) = _read_msproject_xml(data) if name.lower().endswith(".xml") else _read_table(name, data)
    if not records:
        raise ImportFailure("The file has a header but no data rows.")
    if len(records) > MAX_RECORDS:
        raise ImportFailure(f"More than {MAX_RECORDS} rows.")

    pairs = {_norm(c) for c in columns}
    detected_metrics = {n: c for c in columns if (n := _metric_name(c))}
    detected_tasks, used = {}, set()
    for field, aliases in TASK_ALIASES.items():
        for alias in aliases:
            column = next((c for c in columns if _norm(c) == _norm(alias) and c not in used), None)
            if column:
                detected_tasks[field] = column
                used.add(column)
                break
    # Microsoft Project calls its summary-row flag "Summary"; Jira uses "Summary" for the title.
    if detected_tasks.get("title") and _norm(detected_tasks["title"]) == "summary":
        values = {_norm(r.get(detected_tasks["title"], "")) for r in records}
        if values <= {"yes", "no", ""}:
            detected_tasks["summary_flag"] = detected_tasks.pop("title")
    is_tasks = ("title" in detected_tasks or "id" in detected_tasks) and any(
        f in detected_tasks for f in ("status", "percent", "due"))
    if not is_tasks and not detected_metrics and not {"metric", "value"} <= pairs and not mapping:
        raise ImportFailure("No recognised columns. Provide a column mapping, or use headers such as "
                            "'Status', 'Due Date', 'Summary' or metric names such as 'overdue_tasks'.")
    kind = "task_list" if is_tasks or (mapping and set(mapping) & {"title", "status", "due", "id"}) else "metrics_table"
    allowed = TASK_ALIASES if kind == "task_list" else METRIC_FIELDS
    chosen = dict(detected_tasks if kind == "task_list" else detected_metrics)
    for field, column in (mapping or {}).items():
        if field not in allowed:
            raise ImportFailure(f"Unknown mapping field '{field}'.")
        if column in (None, ""):
            chosen.pop(field, None)
        elif column not in columns:
            raise ImportFailure(f"Mapped column '{column}' is not in the file.")
        else:
            chosen[field] = column

    result = {"format": fmt, "kind": kind, "columns": columns, "mapping": chosen, "as_of": as_of.isoformat(),
              "fields": list(allowed), "records_read": len(records), "records_used": 0, "duplicates": 0,
              "errors": [], "warnings": [], "metrics": {}, "unavailable": [], "context": {}, "sample": []}
    if kind == "task_list":
        _from_tasks(records, chosen, as_of, date_order, result)
    else:
        _from_metric_table(columns, records, chosen, result)
    result["unmapped_columns"] = [c for c in columns if c not in result["mapping"].values()]
    result["warnings"] = list(dict.fromkeys(result["warnings"]))[:50]
    result["error_count"], result["errors"] = len(result["errors"]), result["errors"][:100]
    if not result["metrics"]:
        raise ImportFailure("No metric could be calculated from this file. " +
                            " ".join(e["message"] for e in result["errors"][:3]))
    return result