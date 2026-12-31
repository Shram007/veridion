"""Command line for AI QA Engineer: run one live test and print the result."""
import argparse
import json
import os
import sys

from dotenv import load_dotenv

from agent.browser_use_cloud import BrowserUseError
from agent.models import AGENT_MODELS
from agent.qa_agent import QAAgent
from agent.targets import TargetError
from sentry.init_sentry import init_sentry


def parse_args(argv=None):
    names = ", ".join(name for name, _ in AGENT_MODELS if name)
    parser = argparse.ArgumentParser(description="Test a website with an AI browser agent.")
    parser.add_argument("--url", required=True, help="public address to test")
    parser.add_argument("--scenario", required=True, help="what to test, in plain words")
    parser.add_argument("--model", "--llm-provider", default=os.getenv("BROWSER_USE_LLM", ""),
                        help=f"model for the browser agent, such as {names}. Left out, Browser Use picks its default")
    parser.add_argument("--daytona", action="store_true", help="run the client inside a throwaway Daytona sandbox")
    parser.add_argument("--api-key", help="Browser Use key (safer: set BROWSER_USE_API_KEY)")
    parser.add_argument("--sentry-dsn", help="send failures to this Sentry project (or set SENTRY_DSN)")
    parser.add_argument("--output", choices=["text", "json"], default="text")
    return parser.parse_args(argv)


def as_text(result):
    lines = [
        f"{'PASSED' if result['success'] else 'FAILED'}  {result['url']}",
        f"Scenario: {result['scenario']}",
    ]
    if result["details"]:
        lines.append(f"\n{result['details']}")
    if not result["success"]:
        lines.append(f"\nError: {result['error']}")
        lines.append(f"\nWhy it probably failed (written by {result['analysis_by']}):\n{result['analysis']}")
        lines.append(f"\nSentry: {result['sentry_event_id'] or 'off, nothing sent'}")
    if result["cost_usd"]:
        lines.append(f"\nCost: ${result['cost_usd']}")
    return "\n".join(lines)


def main(argv=None):
    load_dotenv()
    args = parse_args(argv)
    init_sentry(args.sentry_dsn)
    try:
        agent = QAAgent(model=args.model, api_key=args.api_key, use_daytona=args.daytona)
        result = agent.run_test(args.scenario, args.url)
    except (TargetError, BrowserUseError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2) if args.output == "json" else as_text(result))
    return 0 if result["success"] else 1


if __name__ == "__main__":
    sys.exit(main())
