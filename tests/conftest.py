import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))

SETTINGS = [
    "BROWSER_USE_API_KEY", "QA_ACCESS_TOKEN", "BROWSER_USE_BASE_URL", "MAX_COST_USD", "LLM_PROVIDER",
    "OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_BASE_URL", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL",
    "ANTHROPIC_BASE_URL", "SENTRY_DSN", "DAYTONA_API_KEY",
]


@pytest.fixture(autouse=True)
def no_real_settings(monkeypatch):
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)


class FakeServer:
    """Stands in for the outside services. Tests set `answer(method, path, body)` and read `calls`."""

    def __init__(self):
        self.calls = []
        self.answer = lambda method, path, body: (200, {})
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def _serve(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    body = json.loads(raw) if raw else None
                except ValueError:
                    body = raw
                fake.calls.append({"method": self.command, "path": self.path, "body": body, "headers": dict(self.headers)})
                status, data = fake.answer(self.command, self.path, body)
                payload = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = do_POST = _serve

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def fake():
    server = FakeServer()
    yield server
    server.server.shutdown()
