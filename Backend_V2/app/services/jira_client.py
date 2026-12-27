import csv
import io
import re
from urllib.parse import urlparse

import httpx


MAX_JIRA_ISSUES = 1000


class JiraConnectionError(Exception):
    pass


def validate_jira_url(jira_url: str) -> tuple[str, str]:
    parsed = urlparse(jira_url.strip())

    if parsed.scheme != "https":
        raise JiraConnectionError("Jira URL must use HTTPS.")

    if parsed.username or parsed.password or parsed.port not in (None, 443):
        raise JiraConnectionError("Invalid Jira URL.")

    if parsed.query or parsed.fragment:
        raise JiraConnectionError("Jira URL must not contain query parameters or fragments.")

    host = (parsed.hostname or "").lower()

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.atlassian\.net", host):
        raise JiraConnectionError("Only Jira Cloud atlassian.net URLs are supported.")

    match = re.search(
        r"/(?:jira/software/)?projects/([A-Z][A-Z0-9_]{0,19})",
        parsed.path,
    )

    if not match:
        match = re.search(
            r"/browse/([A-Z][A-Z0-9_]{0,19})-\d+",
            parsed.path,
        )

    if not match:
        raise JiraConnectionError("Could not find a Jira project key in the URL.")

    return f"https://{host}", match.group(1)


def _get_blockers(issue: dict) -> str:
    blockers = []

    for link in issue.get("fields", {}).get("issuelinks", []):
        link_type = link.get("type", {})
        description = str(link_type.get("inward", "")).lower()
        inward_issue = link.get("inwardIssue")

        if inward_issue and (
            "block" in description
            or str(link_type.get("name", "")).lower() == "blocks"
        ):
            blockers.append(inward_issue.get("key", ""))

    return ", ".join(item for item in blockers if item)


def fetch_jira_csv(jira_url: str) -> tuple[str, bytes]:
    site_url, project_key = validate_jira_url(jira_url)

    rows = []
    next_page_token = None

    try:
        # Public/anonymous access: no email or API token is sent.
        with httpx.Client(
            timeout=20.0,
            follow_redirects=False,
        ) as client:

            while True:
                params = {
                    "jql": f'project = "{project_key}" ORDER BY created DESC',
                    "maxResults": 100,
                    "fields": (
                        "summary,status,issuetype,priority,duedate,"
                        "timetracking,issuelinks"
                    ),
                }

                if next_page_token:
                    params["nextPageToken"] = next_page_token

                response = client.get(
                    f"{site_url}/rest/api/3/search/jql",
                    params=params,
                )

                if response.status_code in (401, 403):
                    raise JiraConnectionError(
                        "This Jira project does not allow anonymous access."
                    )

                if response.status_code == 404:
                    raise JiraConnectionError(
                        "Jira project or API endpoint was not found."
                    )

                if response.status_code == 429:
                    raise JiraConnectionError(
                        "Jira rate limit reached. Please try again later."
                    )

                response.raise_for_status()
                data = response.json()

                for issue in data.get("issues", []):
                    fields = issue.get("fields", {})
                    tracking = fields.get("timetracking") or {}
                    status = fields.get("status") or {}
                    issue_type = fields.get("issuetype") or {}
                    priority = fields.get("priority") or {}

                    rows.append({
                        "Issue key": issue.get("key", ""),
                        "Summary": fields.get("summary", ""),
                        "Status": status.get("name", ""),
                        "Issue Type": issue_type.get("name", ""),
                        "Priority": priority.get("name", "") if priority else "",
                        "Due Date": fields.get("duedate") or "",
                        "Original Estimate": tracking.get(
                            "originalEstimateSeconds", ""
                        ),
                        "Time Spent": tracking.get("timeSpentSeconds", ""),
                        "Blocked By": _get_blockers(issue),
                    })

                    if len(rows) >= MAX_JIRA_ISSUES:
                        break

                if len(rows) >= MAX_JIRA_ISSUES:
                    break

                next_page_token = data.get("nextPageToken")

                if not next_page_token:
                    break

    except JiraConnectionError:
        raise
    except httpx.HTTPStatusError as exc:
        raise JiraConnectionError(
            f"Jira returned an HTTP error ({exc.response.status_code})."
        ) from None
    except httpx.RequestError:
        raise JiraConnectionError(
            "Could not connect to Jira. Check the URL and internet connection."
        ) from None
    except ValueError:
        raise JiraConnectionError(
            "Jira returned an invalid response."
        ) from None

    if not rows:
        raise JiraConnectionError(
            "No issues were found. The project may be private or empty."
        )

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

    return project_key, output.getvalue().encode("utf-8-sig")