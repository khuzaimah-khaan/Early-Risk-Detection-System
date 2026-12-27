"""Browser end-to-end check of the built frontend against the real API and PostgreSQL.

Needs: tests/e2e_server.py on :8000, the frontend on :5173, `pip install playwright`.
The Gemini call is replayed by e2e_server.py; everything else is real.
Usage: python tests/browser_e2e.py SCREENSHOT_DIR [CHROMIUM_PATH]
"""
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = "http://localhost:5173"
SAMPLES = Path(__file__).resolve().parents[2] / "samples"
SHOTS = Path(sys.argv[1])
results, console = [], []


def step(ident, description, action):
    try:
        action()
        results.append((ident, description, "PASS", ""))
    except Exception as error:  # record and carry on so every step is reported
        results.append((ident, description, "FAIL", str(error).splitlines()[0][:200]))
        page.screenshot(path=str(SHOTS / f"{ident}-fail.png"), full_page=True)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=sys.argv[2] if len(sys.argv) > 2 else None, args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.set_default_timeout(15000)
    page.on("console", lambda m: m.type == "error" and console.append(m.text))
    page.on("pageerror", lambda e: console.append(str(e)))
    shot = lambda name: page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)

    def create():
        page.goto(f"{BASE}/projects")
        page.get_by_role("button", name="Create project").first.click()
        page.get_by_label("Project name").fill("Demo portal")
        page.get_by_label("Current phase").select_option("Development")
        page.locator(".modal button.primary").click()
        expect(page.locator("tbody tr")).to_contain_text("Demo portal")
        page.get_by_role("link", name="Open").click()
        expect(page.locator("h1")).to_have_text("Demo portal")

    def import_csv():
        page.get_by_label("File").set_input_files(str(SAMPLES / "jira_export.csv"))
        page.get_by_label("Status date").fill("2026-12-16")
        page.get_by_role("button", name="Preview import").click()
        expect(page.locator(".preview")).to_contain_text("Nothing is saved until you confirm")
        shot("02-import-preview")
        page.get_by_role("button", name="Confirm import").click()
        expect(page.locator(".successnote")).to_contain_text("Imported")

    def upload():
        page.get_by_role("link", name="Manage documents").click()
        page.locator(".dropzone input").set_input_files(str(SAMPLES / "status_report.pdf"))
        page.get_by_role("button", name="Upload 1 document(s)").click()
        expect(page.locator(".projectrow")).to_contain_text("status_report.pdf")

    def analyse():
        page.get_by_role("button", name="Analyse").click()
        expect(page.locator(".indicators .evidence").first).to_contain_text("Excerpt found in the document")
        shot("03-statements")

    def run():
        page.get_by_role("link", name="Assessments").click()
        page.get_by_role("button", name="Run assessment").click()
        expect(page.locator(".assessmenttop .tag")).to_have_text("REQUIRES_REVIEW")
        shot("04-assessment")

    def register():
        page.get_by_role("link", name="Open risk register").click()
        expect(page.locator(".riskrow").first).to_be_visible()
        expect(page.locator(".risklist")).to_contain_text("Combined")
        shot("05-register")

    def detail():
        page.locator(".riskrow", has_text="Schedule delay").click()
        expect(page.locator("h1")).to_have_text("Schedule delay")
        expect(page.locator(".content")).to_contain_text("SEI mapping not verified")
        expect(page.locator(".content")).to_contain_text("overdue_task_ratio")
        expect(page.locator(".content")).to_contain_text("Page 1")
        shot("06-risk-detail")

    def review():
        page.get_by_label("Reviewer note").fill("Checked against the board.")
        page.get_by_role("button", name="Confirm risk").click()
        expect(page.locator(".severityline")).to_contain_text("Confirmed")
        page.reload()
        expect(page.locator(".content")).to_contain_text("Checked against the board.")

    def rate_unscored():
        page.get_by_role("link", name="Risk register").click()
        page.locator(".riskrow", has_text="Testing and release quality").click()
        page.get_by_label("Likelihood (optional").select_option("4")
        page.get_by_label("Impact (optional").select_option("3")
        page.get_by_role("button", name="Confirm risk").click()
        expect(page.locator(".measuregrid")).to_contain_text("12")

    def report():
        page.get_by_role("link", name="Reports & audit").click()
        page.get_by_role("button", name="Retrieve report").click()
        expect(page.locator(".report")).to_contain_text("Demo portal: risk assessment report")
        expect(page.locator(".report")).to_contain_text("Checked against the board.")
        shot("07-report")

    def overview():
        page.get_by_role("link", name="Overview").click()
        expect(page.locator(".statgrid")).to_contain_text("From 1 assessed project(s)")
        expect(page.locator(".statgrid")).to_contain_text("100%")
        shot("01-overview")

    def other_pages():
        for path, text in [("/recommendations", "Recommendations"), ("/settings", "API configuration")]:
            page.goto(f"{BASE}{path}")
            expect(page.locator(".content")).to_contain_text(text)
        shot("08-settings")

    def bad_upload():
        page.goto(f"{BASE}/documents")
        page.locator(".dropzone input").set_input_files({"name": "x.pdf", "mimeType": "application/pdf", "buffer": b"junk"})
        page.get_by_role("button", name="Upload 1 document(s)").click()
        expect(page.locator(".content")).to_contain_text("x.pdf")
        expect(page.locator(".errorbox")).to_be_visible()

    def mobile():
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(f"{BASE}/risk-register")
        expect(page.locator(".riskrow").first).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth") <= 392, "page scrolls sideways on a phone"
        shot("09-mobile")
        page.set_viewport_size({"width": 1440, "height": 900})

    for ident, description, action in [
        ("E2E-01", "Create a project with a phase", create), ("E2E-02", "Preview and import a Jira CSV", import_csv),
        ("E2E-03", "Upload a PDF", upload), ("E2E-04", "Extract statements and validate excerpts (replayed model)", analyse),
        ("E2E-05", "Run an assessment and see its status", run), ("E2E-06", "Risk register shows combined findings", register),
        ("E2E-07", "Risk detail shows metrics, evidence page and SEI warning", detail),
        ("E2E-08", "Confirm a risk; decision survives reload", review), ("E2E-09", "Reviewer rates an unscored risk", rate_unscored),
        ("E2E-10", "Report shows stored results and decisions", report), ("E2E-11", "Overview statistics come from the API", overview),
        ("E2E-12", "Recommendations and settings pages render", other_pages),
        ("E2E-13", "A broken file is refused with a message", bad_upload), ("E2E-14", "Phone width does not overflow", mobile),
    ]:
        step(ident, description, action)
    browser.close()

for row in results:
    print(" | ".join(row))
print("console errors:", [c for c in console if "fonts.g" not in c])
sys.exit(any(r[2] == "FAIL" for r in results))
