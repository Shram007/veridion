"""Web dashboard for AI QA Engineer.

The sample store runs entirely in the visitor's browser and needs no keys.
Live runs cost money, so they need both a Browser Use key and an access token on the server.
"""
import hmac
import os

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

from agent.browser_use_cloud import FINISHED, BrowserUseCloud, BrowserUseError
from agent.models import AGENT_MODELS
from agent.qa_agent import finish, max_cost
from agent.targets import TargetError, check_scenario, check_url
from sentry.init_sentry import init_sentry

load_dotenv()
init_sentry()

# Files in public/ are served by Vercel's CDN when deployed there, and by Flask everywhere else.
app = Flask(__name__, static_folder="public/static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
MIN_TOKEN = 16


def live_enabled():
    return bool(os.getenv("BROWSER_USE_API_KEY")) and len(os.getenv("QA_ACCESS_TOKEN", "")) >= MIN_TOKEN


@app.after_request
def add_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; "
        "form-action 'self'; frame-ancestors 'self'"
    )
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def index():
    return render_template("index.html", live=live_enabled(), models=AGENT_MODELS)


@app.get("/store")
def store():
    return render_template("store.html")


@app.get("/health")
def health():
    return jsonify(status="healthy")


@app.before_request
def guard_live_runs():
    if not request.path.startswith("/api/runs"):
        return None
    if not live_enabled():
        return jsonify(error="Live runs are switched off on this server."), 403
    sent = request.headers.get("X-QA-Token", "")
    if not hmac.compare_digest(sent.encode(), os.environ["QA_ACCESS_TOKEN"].encode()):
        return jsonify(error="That access token isn't right."), 401
    return None


def cloud():
    return BrowserUseCloud(os.getenv("BROWSER_USE_API_KEY"), max_cost_usd=max_cost())


def body():
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}
    return {key: value for key, value in data.items() if isinstance(value, str)}


@app.errorhandler(TargetError)
def bad_target(error):
    return jsonify(error=str(error)), 400


@app.errorhandler(BrowserUseError)
def agent_trouble(error):
    return jsonify(error=str(error)), 502


@app.post("/api/runs")
def start_run():
    data = body()
    url, scenario = check_url(data.get("url")), check_scenario(data.get("scenario"))
    model = data.get("model", "")
    if model not in {name for name, _ in AGENT_MODELS}:
        return jsonify(error="Pick a model from the list."), 400
    return jsonify(id=cloud().start(url, scenario, model)["id"]), 202


@app.get("/api/runs/<uuid:run_id>")
def run_status(run_id):
    client = cloud()
    status = client.get(run_id).get("status")
    done = status in FINISHED
    return jsonify(status=status, done=done, live_url=None if done else client.live_view(run_id))


@app.post("/api/runs/<uuid:run_id>/cancel")
def cancel_run(run_id):
    cloud().cancel(run_id)
    return jsonify(ok=True)


@app.post("/api/runs/<uuid:run_id>/report")
def run_report(run_id):
    data = body()
    scenario = check_scenario(data.get("scenario"))
    run = cloud().get(run_id)
    if run.get("status") not in FINISHED:
        return jsonify(error="That run hasn't finished yet."), 409
    return jsonify(finish(run, data.get("url", "")[:2000], scenario))


if __name__ == "__main__":
    # Local by default. Set HOST=0.0.0.0 only where the network around it is private.
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")))
