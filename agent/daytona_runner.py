"""Runs the Browser Use client inside a throwaway Daytona sandbox.

Optional: `pip install -r requirements-daytona.txt` and set DAYTONA_API_KEY.
"""
import json
from pathlib import Path

CLIENT = Path(__file__).with_name("browser_use_cloud.py")


class DaytonaError(RuntimeError):
    """The sandbox couldn't be created or didn't return a result."""


def run_in_daytona(url, scenario, model, browser_use_key, daytona_key, max_cost_usd=0.5, timeout=300, make_client=None):
    """Create a sandbox, run one test from inside it, and always delete the sandbox."""
    if not daytona_key:
        raise DaytonaError("DAYTONA_API_KEY is not set.")
    client = (make_client or _daytona_client)(daytona_key)
    sandbox = None
    try:
        try:
            sandbox = client.create("py312", wait_seconds=60)
            job = {"url": url, "scenario": scenario, "model": model, "max_cost_usd": max_cost_usd, "timeout": timeout}
            sandbox.fs.write_text("/tmp/browser_use_cloud.py", CLIENT.read_text(encoding="utf-8"))
            sandbox.fs.write_text("/tmp/job.json", json.dumps(job))
            # The key goes in as an environment variable for this one command, never into a file.
            done = sandbox.exec(
                "python3 /tmp/browser_use_cloud.py /tmp/job.json",
                env={"BROWSER_USE_API_KEY": browser_use_key},
                timeout=timeout + 60,
            )
        except Exception as error:
            raise DaytonaError(f"The Daytona sandbox didn't work ({type(error).__name__}).") from error
        for line in reversed((done.stdout or "").splitlines()):
            if line.startswith("RUN_JSON:"):
                run = json.loads(line[len("RUN_JSON:"):])
                run["sandbox_id"] = sandbox.id
                return run
        raise DaytonaError(f"The Daytona sandbox returned no result (exit code {done.exit_code}).")
    finally:
        if sandbox is not None:
            try:
                sandbox.delete()
            except Exception as error:
                print(f"Warning: couldn't delete Daytona sandbox {sandbox.id} ({type(error).__name__}). Delete it in Daytona.")


def _daytona_client(api_key):
    try:
        from daytona import Daytona, DaytonaConfig
    except ImportError:
        raise DaytonaError("Daytona isn't installed. Run: pip install -r requirements-daytona.txt") from None
    return Daytona(DaytonaConfig(api_key=api_key)).v2
