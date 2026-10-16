"""Browser test of the scanner import (Nessus, Burp, ZAP, Nuclei) against a dev stack with demo data.
Run it on a freshly seeded database: it really imports the sample files, so a second run sees them as already imported.
Usage: DEMO_PASSWORD=... python e2e/scanner_smoke.py [shots_dir]"""
import os, sys
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5173")
SHOTS = sys.argv[1] if len(sys.argv) > 1 else "/tmp/claude-0/shots"
FIX = os.path.join(os.path.dirname(__file__), "..", "backend", "tests", "fixtures")
os.makedirs(SHOTS, exist_ok=True)
SUBMIT = "[role=dialog] button.primary"
res, errors = [], []
def chk(n, ok, extra=""): res.append(ok); print(("PASS " if ok else "FAIL ") + n + (f" - {extra}" if extra else ""))

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium", args=["--no-sandbox"])
    pg = b.new_context(viewport={"width": 1440, "height": 900}).new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    pg.goto(BASE + "/login"); pg.fill("input[type=email]", "demo@reportx.example"); pg.fill("input[type=password]", os.environ["DEMO_PASSWORD"])
    pg.click("button[type=submit]"); pg.wait_for_selector("text=/Overview/")
    pg.goto(BASE + "/findings"); pg.wait_for_selector("text=Import scan"); pg.wait_for_selector("tbody tr")
    before = pg.locator("tbody tr").count()

    def preview():  # the preview text, not the page's own "New finding" button
        pg.wait_for_selector("[role=dialog] >> text=/finding\\(s\\)/", timeout=8000)

    def open_dialog():
        pg.click("button:has-text('Import scan')"); pg.wait_for_selector("role=dialog")

    open_dialog(); pg.click(SUBMIT); pg.wait_for_timeout(400)
    chk("preview without a file shows an error", pg.locator("[role=dialog] [role=alert], [role=dialog] .form-error").count() > 0)
    pg.set_input_files("[role=dialog] input[type=file]", os.path.join(FIX, "nessus_sample.nessus")); pg.click(SUBMIT)
    preview(); pg.screenshot(path=f"{SHOTS}/scanner-preview.png")
    chk("preview lists the Nessus findings", all(pg.locator(f"[role=dialog] >> text={t}").count() > 0 for t in ("SSL Certificate Cannot Be Trusted", "SSH Weak MAC Algorithms Enabled")))
    pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
    pg.reload(); pg.wait_for_selector("tbody tr")
    chk("closing the preview saved nothing", pg.locator("tbody tr").count() == before and pg.locator("text=SSL Certificate Cannot Be Trusted").count() == 0)

    open_dialog(); pg.set_input_files("[role=dialog] input[type=file]", os.path.join(FIX, "nessus_sample.nessus")); pg.click(SUBMIT)
    preview(); pg.click("[role=dialog] button.primary:has-text('Import now')")
    pg.wait_for_selector("text=SSL Certificate Cannot Be Trusted", timeout=8000); pg.wait_for_timeout(500)
    chk("confirmed import adds the findings to the list", pg.locator("text=SSH Weak MAC Algorithms Enabled").count() > 0)
    pg.screenshot(path=f"{SHOTS}/scanner-imported.png")

    open_dialog(); pg.set_input_files("[role=dialog] input[type=file]", os.path.join(FIX, "nessus_sample.nessus")); pg.click(SUBMIT)
    pg.wait_for_selector("text=/already imported/", timeout=8000)
    chk("importing the same file again says nothing would change", pg.locator("text=/Everything in this file was already imported/").count() > 0 and pg.locator("[role=dialog] button.primary:has-text('Import now')").is_disabled())
    pg.keyboard.press("Escape")

    for label, fname, expect in (("Burp", "burp_sample.xml", "Cookie without HttpOnly flag set"), ("ZAP", "zap_sample.json", "Cross Site Scripting"), ("Nuclei", "nuclei_sample.jsonl", "Exposed Git Repository")):
        open_dialog(); pg.set_input_files("[role=dialog] input[type=file]", os.path.join(FIX, fname)); pg.click(SUBMIT)
        preview()
        chk(f"{label} file is detected and previewed", pg.locator(f"[role=dialog] >> text={label}").count() > 0 and pg.locator(f"[role=dialog] >> text=/{expect}/").count() > 0)
        pg.click("[role=dialog] button.primary:has-text('Import now')"); pg.wait_for_selector("role=dialog", state="detached", timeout=8000)

    open_dialog(); pg.check("[role=dialog] input[type=checkbox]")
    pg.set_input_files("[role=dialog] input[type=file]", os.path.join(FIX, "nuclei_sample.jsonl")); pg.click(SUBMIT)
    preview()
    chk("including informational results adds the extra rule", pg.locator("[role=dialog] >> text=Technology Detection").count() > 0)
    pg.keyboard.press("Escape")

    open_dialog(); bad = os.path.join(SHOTS, "not-a-scan.txt"); open(bad, "w").write("hello")
    pg.set_input_files("[role=dialog] input[type=file]", bad); pg.click(SUBMIT); pg.wait_for_timeout(800)
    chk("an unrecognised file shows a clear error and nothing is saved", pg.locator("[role=dialog] [role=alert], [role=dialog] .form-error").count() > 0 and pg.locator("[role=dialog] >> text=/Could not recognise|not valid/").count() > 0)
    pg.screenshot(path=f"{SHOTS}/scanner-error.png"); pg.keyboard.press("Escape")
    chk("no console or page errors", not errors, errors[:2])
    b.close()
sys.exit(0 if all(res) else 1)
