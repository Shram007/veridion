import pytest

import app as web
import cli

TOKEN = "a-long-enough-token"
RUN = "00000000-0000-4000-8000-000000000001"


@pytest.fixture
def client():
    return web.app.test_client()


@pytest.fixture
def live(monkeypatch, fake):
    monkeypatch.setenv("BROWSER_USE_API_KEY", "bu-key")
    monkeypatch.setenv("QA_ACCESS_TOKEN", TOKEN)
    monkeypatch.setenv("BROWSER_USE_BASE_URL", fake.url)
    monkeypatch.setattr(web, "check_url", lambda url: url)
    return {"X-QA-Token": TOKEN}


def test_pages(client):
    home = client.get("/")
    assert home.status_code == 200 and b"Live tests are off here" in home.data
    assert "frame-ancestors 'self'" in home.headers["Content-Security-Policy"]
    assert client.get("/store").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/health").json == {"status": "healthy"}


def test_old_open_endpoints_are_gone(client):
    assert client.post("/api/run-test", json={"url": "https://example.com", "scenario": "x"}).status_code in (404, 405)
    assert client.get("/api/results").status_code == 404
    assert client.get("/api/sandbox-info").status_code == 404


@pytest.mark.parametrize("settings", [
    {}, {"BROWSER_USE_API_KEY": "k"}, {"QA_ACCESS_TOKEN": TOKEN}, {"BROWSER_USE_API_KEY": "k", "QA_ACCESS_TOKEN": "short"},
])
def test_live_runs_are_off_unless_fully_set_up(client, monkeypatch, fake, settings):
    monkeypatch.setenv("BROWSER_USE_BASE_URL", fake.url)
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    sent = client.post("/api/runs", json={"url": "https://example.com", "scenario": "x"}, headers={"X-QA-Token": settings.get("QA_ACCESS_TOKEN", "")})
    assert sent.status_code == 403
    assert fake.calls == []


def test_wrong_token_costs_nothing(client, live, fake):
    for headers in ({}, {"X-QA-Token": "wrong"}):
        for method, path in (("post", "/api/runs"), ("get", f"/api/runs/{RUN}"), ("post", f"/api/runs/{RUN}/cancel"), ("post", f"/api/runs/{RUN}/report")):
            assert getattr(client, method)(path, json={}, headers=headers).status_code == 401
    assert fake.calls == []


def test_live_run_from_start_to_report(client, live, fake):
    state = {"status": "running"}

    def answer(method, path, body):
        if path == "/runs":
            return 200, {"id": RUN}
        if "/events" in path:
            return 200, {"events": [{"type": "browser.ready", "data": {"live_view_url": "https://live.example/1"}}]}
        return 200, {"id": RUN, **state}

    fake.answer = answer
    job = {"url": "https://example.com", "scenario": "buy two", "model": ""}
    assert client.post("/api/runs", json=job, headers=live).json == {"id": RUN}
    assert client.get(f"/api/runs/{RUN}", headers=live).json == {"status": "running", "done": False, "live_url": "https://live.example/1"}
    assert client.post(f"/api/runs/{RUN}/report", json=job, headers=live).status_code == 409
    state.update(status="completed", output={"passed": False, "summary": "s", "failed_step": "Pay", "expected": "$96", "actual": "$48"})
    assert client.get(f"/api/runs/{RUN}", headers=live).json["done"] is True
    report = client.post(f"/api/runs/{RUN}/report", json=job, headers=live).json
    assert (report["success"], report["step"], report["analysis_by"]) == (False, "Pay", "rules")
    assert client.post(f"/api/runs/{RUN}/cancel", headers=live).json == {"ok": True}


def test_bad_input(client, live, fake, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setenv("BROWSER_USE_API_KEY", "bu-key")
    monkeypatch.setenv("QA_ACCESS_TOKEN", TOKEN)
    monkeypatch.setenv("BROWSER_USE_BASE_URL", fake.url)
    for job in ({"url": "http://127.0.0.1", "scenario": "x"}, {"url": "http://169.254.169.254", "scenario": "x"}, {"url": 5, "scenario": []}):
        assert client.post("/api/runs", json=job, headers=live).status_code == 400
    assert client.post("/api/runs", data="not json", headers=live).status_code == 400
    assert client.get("/api/runs/not-an-id", headers=live).status_code == 404
    assert fake.calls == []


def test_unknown_model(client, live, fake):
    sent = client.post("/api/runs", json={"url": "https://example.com", "scenario": "x", "model": "gpt-4"}, headers=live)
    assert sent.status_code == 400 and fake.calls == []


def test_cli(monkeypatch, fake, capsys):
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setattr("agent.qa_agent.check_url", lambda url: url)
    assert cli.main(["--url", "https://example.com", "--scenario", "x"]) == 2
    monkeypatch.setenv("BROWSER_USE_API_KEY", "bu-key")
    monkeypatch.setenv("BROWSER_USE_BASE_URL", fake.url)
    verdict = {"passed": False, "summary": "s", "failed_step": "Pay", "expected": "$96", "actual": "$48"}
    fake.answer = lambda method, path, body: (200, {"id": RUN, "status": "completed", "output": verdict})
    assert cli.main(["--url", "https://example.com", "--scenario", "x"]) == 1
    text = capsys.readouterr().out
    assert "FAILED" in text and "Sentry: off, nothing sent" in text
    verdict["passed"] = True
    assert cli.main(["--url", "https://example.com", "--scenario", "x", "--output", "json"]) == 0
