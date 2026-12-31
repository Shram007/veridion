"""Uses the real page in a real browser. Set SHOTS=folder to keep pictures."""
import os
import re
import threading
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")
from werkzeug.serving import make_server  # noqa: E402

import app as web  # noqa: E402

expect = playwright.expect
SHOTS = os.getenv("SHOTS")
DEVICES = {
    "laptop": ("chromium", {"viewport": {"width": 1366, "height": 850}}),
    "phone": ("chromium", {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2}),
    "iphone": ("webkit", {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2}),
}


@pytest.fixture(scope="module")
def site():
    server = make_server("127.0.0.1", 0, web.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="module")
def engine():
    with playwright.sync_playwright() as runner:
        yield runner


@pytest.fixture(params=DEVICES)
def page(request, engine, site):
    kind, options = DEVICES[request.param]
    browser = getattr(engine, kind).launch()
    page = browser.new_context(reduced_motion="reduce", **options).new_page()
    page.device = request.param
    problems = page.problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on("console", lambda message: problems.append(message.text) if message.type == "error" else None)
    page.on("request", lambda sent: None if sent.url.startswith((site, "data:")) else problems.append(f"outside request: {sent.url}"))
    page.goto(site)
    yield page
    browser.close()
    assert problems == []


def shot(page, name, full=True):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        before = len(page.problems)
        page.screenshot(path=f"{SHOTS}/{name}-{page.device}.png", full_page=full)
        # In WebKit, Playwright adds its own style while it takes a picture and the page's policy refuses it.
        del page.problems[before:]


def fits(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_checkout_bug_is_found_explained_and_fixed(page):
    fits(page)
    shot(page, "1-start")
    page.get_by_role("button", name="Run test").click()
    result = page.locator(".result").first
    expect(result).to_contain_text("Failed", timeout=20000)
    expect(result).to_contain_text("An order total of $96.00 (2 × $48.00)")
    expect(result).to_contain_text("Saw$48.00")
    expect(result).to_contain_text("quantity is most likely left out")
    expect(result).to_contain_text("fixed rules, not an AI model")
    expect(page.locator("#countFailed")).to_have_text("1")
    expect(page.locator("#steps .failed")).to_have_text("Check the total is $96.00")
    result.get_by_text("What a live run would send to Sentry").click()
    expect(result.locator("pre")).to_contain_text('"message": "QA test failed: $48.00"')
    fits(page)
    shot(page, "3-failure-report")
    result.get_by_text("What a live run would send to Sentry").click()
    page.evaluate("document.querySelector('.watch').scrollIntoView()")
    shot(page, "2-failed-check", full=False)
    result.get_by_role("button", name="Run it again with the bugs fixed").click()
    expect(page.locator("#countPassed")).to_have_text("1", timeout=20000)
    expect(page.locator(".result").first).to_contain_text("All 8 steps worked.")
    shot(page, "4-fixed")


def test_run_all_and_filters(page):
    page.get_by_role("button", name="Run all three").click()
    expect(page.locator("#countAll")).to_have_text("3", timeout=40000)
    expect(page.locator("#countPassed")).to_have_text("1")
    expect(page.locator(".result").first).to_contain_text("“Returns” link leads to a page that doesn’t exist")
    page.get_by_role("button", name="Passed", exact=True).click()
    expect(page.locator(".result")).to_have_count(1)
    expect(page.locator(".result")).to_contain_text("Login flow")
    page.get_by_role("button", name="All", exact=True).click()
    page.get_by_label("Bugs fixed").check()
    page.get_by_role("button", name="Run all three").click()
    expect(page.locator("#countPassed")).to_have_text("4", timeout=40000)
    expect(page.locator("#countFailed")).to_have_text("2")


def test_live_tab_when_off(page):
    page.get_by_role("tab", name="Your own site").click()
    expect(page.get_by_role("heading", name="Live tests are off here")).to_be_visible()
    fits(page)
    shot(page, "5-your-own-site")


def test_keyboard_and_stop(engine, site):
    browser = engine.chromium.launch()
    page = browser.new_page()
    page.goto(site)
    page.get_by_role("tab", name="Sample store").focus()
    page.keyboard.press("ArrowRight")
    expect(page.get_by_role("tab", name="Your own site")).to_be_focused()
    page.keyboard.press("ArrowLeft")
    page.get_by_role("button", name="Run test").press("Enter")
    page.get_by_role("button", name="Stop").click()
    expect(page.locator("#steps")).to_contain_text("Stopped.", timeout=10000)
    expect(page.get_by_role("button", name="Run test")).to_be_enabled()
    expect(page.locator("#countAll")).to_have_text("0")
    page.get_by_role("button", name="Run test").click()  # to the end, with the cursor moving
    expect(page.locator("#countFailed")).to_have_text("1", timeout=30000)
    browser.close()


def test_live_form(engine, site, monkeypatch, fake):
    run = "00000000-0000-4000-8000-000000000001"
    monkeypatch.setenv("BROWSER_USE_API_KEY", "bu-key")
    monkeypatch.setenv("QA_ACCESS_TOKEN", "a-long-enough-token")
    monkeypatch.setenv("BROWSER_USE_BASE_URL", fake.url)
    monkeypatch.setattr(web, "check_url", lambda url: url)
    verdict = {"passed": False, "summary": "s", "failed_step": "Search", "expected": "a result", "actual": "<img src=x onerror=alert(1)>"}
    fake.answer = lambda method, path, body: (200, {"id": run, "status": "completed", "output": verdict, "model": "bu-4.0", "totalCostUsd": "0.03"})
    browser = engine.chromium.launch()
    page = browser.new_page()
    page.goto(site)
    page.get_by_role("tab", name="Your own site").click()
    page.get_by_label("Address").fill("https://example.com")
    page.get_by_label("What to test").fill("search")
    page.get_by_label("Access token").fill("wrong-token-here")
    page.locator("#runLive").click()
    expect(page.locator("#liveStatus")).to_have_text("That access token isn't right.")
    page.get_by_label("Access token").fill("a-long-enough-token")
    page.locator("#runLive").click()
    result = page.locator(".result").first
    expect(result).to_contain_text("<img src=x onerror=alert(1)>", timeout=15000)
    expect(result.locator("img")).to_have_count(0)
    expect(result).to_contain_text("Cost: $0.03")
    expect(result).to_contain_text(re.compile("Sentry is off"))
    browser.close()
