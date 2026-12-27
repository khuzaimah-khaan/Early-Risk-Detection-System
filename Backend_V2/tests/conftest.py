"""Backend tests run against a real PostgreSQL database.

Set TEST_DATABASE_URL to a throw-away database whose name contains "test"; its tables are dropped.
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

URL = os.getenv("TEST_DATABASE_URL", "")
if not URL or "test" not in URL.rsplit("/", 1)[-1]:
    raise pytest.UsageError("Set TEST_DATABASE_URL to a throw-away PostgreSQL database with 'test' in its name.")
os.environ["DATABASE_URL"] = URL
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="erd-test-uploads-")
os.environ["GEMINI_API_KEY"] = ""           # never call the real API from tests
os.environ["MAX_UPLOAD_MB"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.db.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.extraction import GeminiExtractor, get_extractor  # noqa: E402
from fakes import FakeGeminiClient, replay_responder  # noqa: E402


@pytest.fixture(autouse=True)
def clean_database():
    import app.models  # noqa: F401
    Base.metadata.drop_all(engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def use_gemini():
    """Install a replayed Gemini client; returns it so a test can read the prompts."""
    def install(responder=replay_responder):
        fake = FakeGeminiClient(responder)
        app.dependency_overrides[get_extractor] = lambda: GeminiExtractor(fake, "replayed-model")
        return fake
    return install


@pytest.fixture
def project(client):
    return client.post("/api/v1/projects", json={"name": "Portal", "methodology": "Agile"}).json()
