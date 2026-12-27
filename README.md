# Early Risk Detection and Prediction System for Software Project Management

A decision-support tool that identifies and assesses software project risks from two sources:
statements in project documents (read by Gemini, then checked against the file) and structured
project metrics. A person reviews every finding. It does not predict whether a project will fail.

| Folder | What it is | Area owner |
|---|---|---|
| `Frontend/` | React, TypeScript, Vite | Khuzaimah Khan |
| `Risk_Engine/` | Python risk engine, knowledge base, tests | Ahsan |
| `Backend_V2/` | FastAPI, PostgreSQL, parsing, Gemini, review | Tayyaba |
| `ML_Model/` | Experimental baseline on synthetic labels (not used by the app) | |
| `evaluation/` | Pilot kit for experiments A, B, C | |
| `samples/` | Invented demo files | |
| `Backend/` | Earlier prototypes, kept for reference; not part of the app | |

Start with [docs/03_SETUP_WINDOWS.md](docs/03_SETUP_WINDOWS.md). Other documents are in `docs/`.
