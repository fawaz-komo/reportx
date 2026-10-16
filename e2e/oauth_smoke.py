"""Browser test of provider sign-in against e2e/oauth_dev_stack.py (fake Google). Usage: python e2e/oauth_smoke.py [shots_dir]"""
import os, sys
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5173")
SHOTS = sys.argv[1] if len(sys.argv) > 1 else "/tmp/claude-0/oauth-shots"
os.makedirs(SHOTS, exist_ok=True)
results, errors = [], []

def check(name, ok, extra=""):
    results.append(ok); print(("PASS " if ok else "FAIL ") + name + (f" - {extra}" if extra else ""))

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium", args=["--no-sandbox"])
    page = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE + "/login"); page.wait_for_selector("text=Continue with Google")
    page.screenshot(path=f"{SHOTS}/login-buttons.png")
    check("login shows only configured providers", page.locator("text=Continue with GitHub").count() == 0 and page.locator("text=Continue with Apple").count() == 0)
    check("email and password form still present", page.locator("input[type=password]").count() == 1)
    page.click("text=Continue with Google")
    page.wait_for_selector("text=/Overview|Good (morning|afternoon|evening)/i", timeout=10000)
    check("provider sign-in lands in the app", True)
    check("code removed from the URL", "code=" not in page.url, page.url)
    page.goto(BASE + "/settings"); page.wait_for_selector("text=signs in with an external provider")
    check("settings hides password form for provider-only account", page.locator("text=Change password").count() == 0)
    page.screenshot(path=f"{SHOTS}/settings.png")
    page.reload(); page.wait_for_selector("text=signs in with an external provider")
    check("session survives reload", True)
    b.close()

print("page errors:", errors[:3])
print(f"{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
