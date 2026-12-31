"""Sends failed tests to Sentry."""
import os

import sentry_sdk


def init_sentry(dsn=None):
    """Turn Sentry on if a DSN is set. Returns whether it is on."""
    dsn = dsn or os.getenv("SENTRY_DSN")
    if not dsn:
        return False
    sentry_sdk.init(dsn=dsn, environment=os.getenv("ENVIRONMENT", "development"), before_send=_without_request)
    return True


def _without_request(event, hint):
    """Drop request headers and bodies, which would include the access token."""
    event.pop("request", None)
    return event


def build_event(result):
    """What Sentry gets for one failed test. The page shows the same shape for the sample store."""
    finished = result.get("status") == "completed"
    return {
        "level": "error" if finished else "warning",
        "message": f"QA test {'failed' if finished else 'did not finish'}: {result.get('error') or 'no reason given'}",
        "tags": {"source": "ai-qa-engineer", "status": str(result.get("status"))},
        "contexts": {
            "qa_test": {
                key: result.get(key)
                for key in ("url", "scenario", "step", "expected", "actual", "run_id", "analysis")
            }
        },
    }


def report_failure(result):
    """Log a failed test. Returns the Sentry event id, or None if Sentry is off."""
    if not sentry_sdk.is_initialized():
        return None
    event = build_event(result)
    with sentry_sdk.new_scope() as scope:
        for name, value in event["tags"].items():
            scope.set_tag(name, value)
        for name, value in event["contexts"].items():
            scope.set_context(name, value)
        event_id = scope.capture_message(event["message"], level=event["level"])
    sentry_sdk.flush(timeout=2)
    return event_id
