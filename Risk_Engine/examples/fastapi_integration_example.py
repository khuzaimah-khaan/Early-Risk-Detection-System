"""Example of how the FastAPI backend (Tayyaba) can call the engine.  NOT part of the engine and does not
replace Backend/app.py - copy the call into the real assessment route.

Run (from the repo root):  uvicorn Risk_Engine.examples.fastapi_integration_example:app   (needs: pip install fastapi uvicorn)
"""
from typing import Any, Dict, List, Optional

from fastapi import FastAPI
from pydantic import BaseModel

from risk_engine import assess_project

app = FastAPI()


class AssessRequest(BaseModel):
    project: Optional[Dict[str, Any]] = None
    indicators: List[Dict[str, Any]]


@app.post("/api/v1/risk-engine/assess")
def assess(req: AssessRequest) -> Dict[str, Any]:
    return assess_project(req.project, req.indicators)   # no engine logic duplicated in the API layer
