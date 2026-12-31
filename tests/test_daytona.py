import inspect
import json
from types import SimpleNamespace
from unittest.mock import create_autospec

import pytest

from agent.daytona_runner import DaytonaError, run_in_daytona

v2 = pytest.importorskip("daytona.v2")


def sandbox_client(stdout="", exit_code=0):
    """Fakes checked against the real SDK, so a changed method name or argument fails here."""
    from daytona import Daytona, DaytonaConfig

    real = Daytona(DaytonaConfig(api_key="dtn_not_a_real_key")).v2
    client = create_autospec(type(real), instance=True)
    sandbox = create_autospec(v2.Sandbox, instance=True)
    sandbox.id = "sb-1"
    file_service = inspect.signature(v2.Sandbox.fs.fget, eval_str=False).return_annotation
    sandbox.fs = create_autospec(getattr(v2, str(file_service).strip("'\"")), instance=True)
    sandbox.exec.return_value = SimpleNamespace(stdout=stdout, exit_code=exit_code)
    client.create.return_value = sandbox
    return client, sandbox


def go(client):
    return run_in_daytona("https://example.com", "log in", "", "bu-key", "dt-key", make_client=lambda key: client)


def test_runs_and_cleans_up():
    client, sandbox = sandbox_client('noise\nRUN_JSON:{"id": "r1", "status": "completed"}\n')
    assert go(client) == {"id": "r1", "status": "completed", "sandbox_id": "sb-1"}
    sandbox.delete.assert_called_once_with()
    files = {call.args[0]: call.args[1] for call in sandbox.fs.write_text.call_args_list}
    assert json.loads(files["/tmp/job.json"])["scenario"] == "log in"
    assert not any("bu-key" in text for text in files.values())
    assert sandbox.exec.call_args.kwargs["env"] == {"BROWSER_USE_API_KEY": "bu-key"}


@pytest.mark.parametrize("break_it", ["exec", "output"])
def test_sandbox_is_deleted_when_something_breaks(break_it):
    client, sandbox = sandbox_client("no result here", 1)
    if break_it == "exec":
        sandbox.exec.side_effect = OSError("gone")
    with pytest.raises(DaytonaError):
        go(client)
    sandbox.delete.assert_called_once_with()


def test_missing_key():
    with pytest.raises(DaytonaError, match="DAYTONA_API_KEY"):
        run_in_daytona("https://example.com", "x", "", "bu", None)
