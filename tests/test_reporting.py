import pytest
import sentry_sdk

from agent.qa_agent import finish
from llm_analysis.analyze_failure import analyze_failure
from sentry.init_sentry import init_sentry, report_failure

FAILED = {
    "url": "https://shop.example", "scenario": "buy two", "status": "completed", "success": False, "run_id": "r1",
    "step": "Check the total", "expected": "$96", "actual": "$48", "error": "$48", "details": "Total ignores quantity.",
}


def test_rules_explain_without_a_key():
    text, by = analyze_failure(FAILED)
    assert by == "rules" and "$96" in text and "$48" in text


def test_unfinished_run_is_not_blamed_on_the_site():
    text, by = analyze_failure({"status": "failed", "error": "No credit"})
    assert by == "rules" and "didn't finish" in text


def test_openai_request(fake, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("OPENAI_BASE_URL", fake.url)
    fake.answer = lambda *call: (200, {
        "id": "resp_1", "object": "response", "created_at": 1, "model": "gpt-6-luna", "status": "completed",
        "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
        "output": [{"id": "m", "type": "message", "role": "assistant", "status": "completed",
                    "content": [{"type": "output_text", "text": "The quantity is left out.", "annotations": []}]}],
    })
    assert analyze_failure(FAILED) == ("The quantity is left out.", "gpt-6-luna")
    call = fake.calls[0]
    assert call["path"] == "/responses"
    assert call["body"]["model"] == "gpt-6-luna"
    assert "temperature" not in call["body"]
    assert "Expected: $96" in call["body"]["input"]


def claude_reply(text, stop_reason="end_turn"):
    return {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "stop_reason": stop_reason,
        "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
        "content": [{"type": "thinking", "thinking": "", "signature": "s"}, {"type": "text", "text": text}],
    }


def test_claude_request(fake, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
    fake.answer = lambda *call: (200, claude_reply("The quantity is left out."))
    assert analyze_failure(FAILED) == ("The quantity is left out.", "claude-opus-5-6")
    body = fake.calls[0]["body"]
    assert body["model"] == "claude-opus-5-6"
    assert not {"temperature", "top_p", "top_k"} & set(body)


def test_model_trouble_falls_back_to_rules(fake, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
    fake.answer = lambda *call: (200, claude_reply("", "refusal"))
    text, by = analyze_failure(FAILED)
    assert by == "rules" and "gave no answer" in text
    fake.answer = lambda *call: (400, {"error": {"message": "private"}})
    text, by = analyze_failure(FAILED)
    assert by == "rules" and "private" not in text


@pytest.fixture
def sentry_events():
    sent = []

    class Keep(sentry_sdk.transport.Transport):
        def capture_envelope(self, envelope):
            event = envelope.get_event()
            if event:
                sent.append(event)

    import sentry_sdk as sdk
    original = sdk.init
    try:
        sdk.init = lambda **options: original(transport=Keep, **options)
        assert init_sentry("https://key@o1.ingest.sentry.io/1") is True
    finally:
        sdk.init = original
    yield sent
    sdk.get_global_scope().set_client(None)


def test_a_failed_test_reaches_sentry(sentry_events):
    run = {"id": "r1", "status": "completed", "output": {"passed": False, "summary": "s", "failed_step": "Check the total", "expected": "$96", "actual": "$48"}}
    result = finish(run, "https://shop.example", "buy two")
    assert result["sentry_event_id"]
    event = sentry_events[0]
    assert event["level"] == "error" and "QA test failed: $48" in str(event)
    assert event["contexts"]["qa_test"]["step"] == "Check the total"
    assert event["tags"]["source"] == "ai-qa-engineer"


def test_a_pass_is_not_sent(sentry_events):
    run = {"id": "r1", "status": "completed", "output": {"passed": True, "summary": "ok"}}
    assert finish(run, "https://shop.example", "buy two")["sentry_event_id"] is None
    assert sentry_events == []


def test_sentry_off():
    assert init_sentry() is False
    assert report_failure(FAILED) is None
