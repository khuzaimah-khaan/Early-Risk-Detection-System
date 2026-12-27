# Windows setup and execution guide

These steps were written for Windows 10/11 with PowerShell. The system was built and tested on Linux;
**nobody has run these steps on Windows yet.** Tell the team what differs.

## 1. Install once
- Python 3.12 or 3.13 (the pinned NumPy needs at least 3.12). Tick "Add python.exe to PATH".
- Node.js 20 or newer (tested with 22).
- PostgreSQL 16 or newer. Remember the `postgres` password you choose.

## 2. Create the database
Open "SQL Shell (psql)", log in as `postgres`, then run (choose your own password):

```sql
CREATE USER erd_user WITH PASSWORD 'choose-a-password';
CREATE DATABASE early_risk OWNER erd_user;
CREATE DATABASE early_risk_test OWNER erd_user;
```

## 3. Backend
```powershell
cd Backend_V2
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```
If activation is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

In `.env` set:
- `DATABASE_URL=postgresql://erd_user:choose-a-password@localhost:5432/early_risk`
  (write `@` in a password as `%40`, `#` as `%23`)
- `GEMINI_API_KEY=` your **new** key from Google AI Studio. Leave empty to work with metrics only.

Start it (run from `Backend_V2`):
```powershell
python -m app.db.migrate      # optional: the server also does this at start
uvicorn app.main:app --reload
```
Check <http://127.0.0.1:8000/api/v1/health>. It must say `"database": "connected"`.

**Existing database:** the migration only adds tables and columns. Back up first anyway
(`pg_dump -U erd_user early_risk > backup.sql`). Documents uploaded with the old code have no stored
text positions: delete and upload them again.

## 4. Frontend (second terminal)
```powershell
cd Frontend
npm ci
Copy-Item .env.example .env
npm run dev
```
Open <http://localhost:5173>.

## 5. Check Gemini (not yet verified by anyone)
1. Create a project, upload `samples\status_report.pdf`, press **Analyse**.
2. Expect several statements marked "Excerpt found in the document".
3. An error here usually means a wrong key, no quota, or a model name your key cannot use
   (change `GEMINI_MODEL` in `.env`).

## 6. Demo (about five minutes)
1. **Projects**: create "Demo portal", methodology Agile, phase Development.
2. Open it. Under **Project metrics** choose `samples\jira_export.csv`, set status date `2026-12-16`,
   press **Preview import**, then **Confirm import**.
3. **Manage documents**: upload `samples\status_report.pdf`, press **Analyse**, open **Statements**.
4. **Assessments**: press **Run assessment**. REQUIRES_REVIEW is expected.
5. **Risk register**: open *Schedule delay*. Show both evidence sources and the unverified SEI warning.
6. Confirm it with a note. Open *Testing and release quality* and change likelihood and impact.
7. **Reports & audit**: retrieve the report and print to PDF.

Without a Gemini key, skip step 3: findings are then metric-derived only.

## 7. Tests
```powershell
cd Risk_Engine
python -m pytest -q

cd ..\Backend_V2
pip install -r requirements-dev.txt
$env:TEST_DATABASE_URL="postgresql://erd_user:choose-a-password@localhost:5432/early_risk_test"
python -m pytest -q tests
```
Run these with the same virtual environment active. The backend tests **drop all tables** in the test
database, and refuse to start unless its name contains `test`.

## 8. Common problems
| Symptom | Cause |
|---|---|
| "Failed to fetch" in the browser | Backend not running, or the page is on an origin not listed in `CORS_ORIGINS` |
| `-e ../Risk_Engine` fails | `pip install` was not run from inside `Backend_V2` |
| `ModuleNotFoundError: risk_engine` | Virtual environment not active |
| `password authentication failed` | `DATABASE_URL` does not match step 2 |
| Upload refused with 409 | Same file name or content already uploaded to this project |
