"""Runs one test with an AI browser agent, then reports what failed and why."""
import os

from agent.browser_use_cloud import BrowserUseCloud, read_verdict
from agent.targets import check_scenario, check_url
from llm_analysis.analyze_failure import analyze_failure
from sentry.init_sentry import report_failure


def max_cost():
    try:
        value = float(os.getenv("MAX_COST_USD", "0.5"))
    except ValueError:
        value = 0.5
    return value if value > 0 else 0.5


def finish(run, url, scenario):
    """Read the verdict of a finished run. A failure is explained and sent to Sentry."""
    result = {"url": url, "scenario": scenario, **read_verdict(run)}
    if run.get("sandbox_id"):
        result["sandbox_id"] = run["sandbox_id"]
    result["analysis"] = result["analysis_by"] = result["sentry_event_id"] = None
    if not result["success"]:
        result["analysis"], result["analysis_by"] = analyze_failure(result)
        result["sentry_event_id"] = report_failure(result)
    return result


class QAAgent:
    def __init__(self, model="", api_key=None, use_daytona=False, daytona_api_key=None):
        self.model = model or ""
        self.api_key = api_key or os.getenv("BROWSER_USE_API_KEY")
        self.use_daytona = use_daytona
        self.daytona_api_key = daytona_api_key or os.getenv("DAYTONA_API_KEY")
        self.cloud = BrowserUseCloud(self.api_key, max_cost_usd=max_cost())

    def run_test(self, scenario, url):
        url, scenario = check_url(url), check_scenario(scenario)
        try:
            if self.use_daytona:
                from agent.daytona_runner import run_in_daytona
                run = run_in_daytona(url, scenario, self.model, self.api_key, self.daytona_api_key, max_cost())
            else:
                run = self.cloud.run(url, scenario, self.model)
        except RuntimeError as error:
            # The test never got a verdict. That is our problem, not the site's.
            run = {"status": "failed", "error": str(error)}
        return finish(run, url, scenario)
