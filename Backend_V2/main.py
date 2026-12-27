"""Kept so that "uvicorn main:app" serves the same application as "uvicorn app.main:app"."""
from app.main import app
