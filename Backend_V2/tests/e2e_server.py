"""TEST-ONLY server: the real application with the Gemini network call replaced by a replay that
quotes phrases from samples/status_report.pdf.  It is NOT evidence that the live model works."""
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import uvicorn  # noqa: E402

from app.main import app  # noqa: E402
from app.services.extraction import GeminiExtractor, get_extractor  # noqa: E402
from fakes import FakeGeminiClient, replay_responder  # noqa: E402

app.dependency_overrides[get_extractor] = lambda: GeminiExtractor(FakeGeminiClient(replay_responder), "REPLAY-not-gemini")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("PORT", "8000")))
