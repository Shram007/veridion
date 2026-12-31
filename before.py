import subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
p = subprocess.Popen([sys.executable, "app.py"], cwd=sys.argv[1])
for _ in range(40):
    try: urllib.request.urlopen("http://127.0.0.1:5000/health"); break
    except Exception: time.sleep(.5)
with sync_playwright() as r:
    b = r.chromium.launch()
    for n, o in {"laptop": dict(viewport=dict(width=1366,height=850)), "phone": dict(viewport=dict(width=390,height=844), is_mobile=True, has_touch=True, device_scale_factor=2)}.items():
        g = b.new_context(**o).new_page(); g.goto("http://127.0.0.1:5000/")
        g.screenshot(path=f"shots/before-1-start-{n}.png", full_page=True)
        g.get_by_role("button", name="Checkout Flow").click()
        g.get_by_role("button", name="Run Test").click(); g.wait_for_selector(".toast.show"); time.sleep(.6)
        g.screenshot(path=f"shots/before-2-run-{n}.png"); print(n, g.locator("#toast").inner_text())
p.kill()
