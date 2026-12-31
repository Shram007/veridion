import json
import subprocess
import sys

import pytest

from agent import browser_use_cloud
from agent.browser_use_cloud import BrowserUseCloud, BrowserUseError, read_verdict

PASS = {"passed": True, "summary": "It worked.", "failed_step": "", "expected": "", "actual": ""}
FAIL = {"passed": False, "summary": "The total was wrong.", "failed_step": "Check the total", "expected": "$96", "actual": "$48"}


def run(output=None, status="completed", **more):
    return {"id": "r1", "status": status, "output": output, "result": None, "error": None, "model": "bu-4.0", "totalCostUsd": "0.04", **more}


def test_start_sends_what_the_api_documents(fake):
    fake.answer = lambda *call: (200, {"id": "r1", "status": "queued"})
    BrowserUseCloud("key", fake.url, 0.25).start("https://example.com", "log in", "gpt-6-luna")
    call = fake.calls[0]
    assert (call["method"], call["path"]) == ("POST", "/runs")
    assert call["headers"]["X-Browser-Use-Api-Key"] == "key"
    assert set(call["body"]) == {"task", "outputSchema", "maxCostUsd", "model"}
    assert call["body"]["maxCostUsd"] == 0.25
    assert "https://example.com" in call["body"]["task"] and "log in" in call["body"]["task"]


def test_no_model_leaves_the_default_to_browser_use(fake):
    fake.answer = lambda *call: (200, {"id": "r1"})
    BrowserUseCloud("key", fake.url).start("https://example.com", "log in")
    assert "model" not in fake.calls[0]["body"]


def test_run_waits_for_the_end(fake):
    states = iter(["queued", "running", "completed"])
    fake.answer = lambda method, path, body: (200, {"id": "r1"} if method == "POST" else run(PASS, next(states)))
    finished = BrowserUseCloud("key", fake.url).run("https://example.com", "log in", sleep=lambda s: None)
    assert read_verdict(finished)["success"] is True


def test_slow_run_is_cancelled_so_it_stops_costing(fake):
    fake.answer = lambda method, path, body: (200, {"id": "r1", "status": "running"})
    clock = iter(range(0, 1000, 100))
    finished = BrowserUseCloud("key", fake.url).run("https://example.com", "x", sleep=lambda s: None, clock=lambda: next(clock))
    assert fake.calls[-1]["path"] == "/runs/r1/cancel"
    assert "stopped after 300 seconds" in read_verdict(finished)["error"]


def test_lost_connection_cancels_and_reports(fake):
    fake.answer = lambda method, path, body: (200, {"id": "r1"}) if path == "/runs" else (500, {})
    with pytest.raises(BrowserUseError):
        BrowserUseCloud("key", fake.url).run("https://example.com", "x", sleep=lambda s: None)
    assert fake.calls[-1]["path"] == "/runs/r1/cancel"


@pytest.mark.parametrize("code, words", [(401, "API key"), (402, "credit"), (429, "too many"), (500, "500")])
def test_errors_are_plain_and_hide_the_reply(fake, code, words):
    fake.answer = lambda *call: (code, {"detail": "secret-detail"})
    with pytest.raises(BrowserUseError, match=words) as caught:
        BrowserUseCloud("key", fake.url).get("r1")
    assert "secret-detail" not in str(caught.value)


def test_live_view_only_accepts_https(fake):
    link = {"value": "https://live.example/x"}
    fake.answer = lambda *call: (200, {"events": [{"type": "browser.ready", "data": {"live_view_url": link["value"]}}]})
    cloud = BrowserUseCloud("key", fake.url)
    assert cloud.live_view("r1") == "https://live.example/x"
    link["value"] = "javascript:alert(1)"
    assert cloud.live_view("r1") is None


def test_verdicts():
    failed = read_verdict(run(FAIL))
    assert (failed["success"], failed["step"], failed["expected"], failed["error"]) == (False, "Check the total", "$96", "$48")
    assert read_verdict(run(None, result="Done.\n" + json.dumps(PASS)))["success"] is True


@pytest.mark.parametrize("finished", [
    run(None, result="RESULT: PASS, all good"), run({"passed": "true"}), run({}), run(PASS, "failed", error="Browser crashed"), run(PASS, "cancelled"), {},
])
def test_anything_unclear_is_a_failure(finished):
    result = read_verdict(finished)
    assert result["success"] is False and result["error"]


def test_client_also_runs_as_a_single_file(fake, tmp_path):
    """This is how it runs inside a Daytona sandbox."""
    fake.answer = lambda method, path, body: (200, {"id": "r1"} if method == "POST" else run(PASS))
    (tmp_path / "client.py").write_text(open(browser_use_cloud.__file__).read())
    (tmp_path / "job.json").write_text(json.dumps({"url": "https://example.com", "scenario": "x", "model": "", "max_cost_usd": 0.5, "timeout": 30}))
    done = subprocess.run([sys.executable, "-I", "client.py", "job.json"], cwd=tmp_path, capture_output=True, text=True, timeout=30,
                          env={"BROWSER_USE_API_KEY": "key", "BROWSER_USE_BASE_URL": fake.url})
    line = done.stdout.strip()
    assert line.startswith("RUN_JSON:"), done.stderr
    assert read_verdict(json.loads(line[9:]))["success"] is True
