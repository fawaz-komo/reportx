"""Headless-Chromium smoke test against a running dev stack (demo data). Usage: python e2e/smoke.py [shots_dir]"""
import sys, os, json
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5173")
SHOTS = sys.argv[1] if len(sys.argv) > 1 else "/tmp/claude-0/shots"
PW = os.environ["DEMO_PASSWORD"]  # the password printed by `python -m scripts.seed`
os.makedirs(SHOTS, exist_ok=True)
errors, results = [], []
SUBMIT = '[role=dialog] button.primary'

def check(name, ok, extra=""):
    results.append((name, ok)); print(("PASS " if ok else "FAIL ") + name + (f" - {extra}" if extra else ""))

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium", args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))

    page.goto(BASE + "/")
    page.wait_for_url("**/login")
    check("unauthenticated visit redirects to login", True)
    page.fill("input[type=email]", "demo@reportx.example"); page.fill("input[type=password]", "wrong-password-1")
    page.click("button[type=submit]"); page.wait_for_timeout(800)
    check("bad password shows error", page.locator("text=/invalid|incorrect|wrong/i").count() > 0)
    page.fill("input[type=password]", PW); page.click("button[type=submit]")
    page.wait_for_selector("text=/Overview|Good (morning|afternoon|evening)/i", timeout=8000)
    page.wait_for_timeout(800); page.screenshot(path=f"{SHOTS}/overview.png")
    check("login works and overview renders", True)
    check("DEMO label visible", page.locator("text=DEMO").count() > 0)

    for path, name, marker in [("/findings", "findings", "Broken object-level"), ("/assets", "assets", "shop.example.test"),
                               ("/evidence", "evidence", "bola-order-request"), ("/notes", "notes", "Testing approach"),
                               ("/reports", "reports", "Draft report"), ("/assessments", "assessments", "Example Retail")]:
        page.goto(BASE + path); page.wait_for_selector(f"text={marker}", timeout=8000); page.wait_for_timeout(300)
        page.screenshot(path=f"{SHOTS}/{name}.png"); check(f"{name} page lists seeded data", True)

    page.goto(BASE + "/findings"); page.click("text=Broken object-level"); page.wait_for_selector("text=F-001")
    page.wait_for_timeout(400); page.screenshot(path=f"{SHOTS}/finding-detail.png"); check("finding detail", True)

    page.goto(BASE + "/graph"); page.wait_for_selector(".graph-canvas canvas", timeout=10000); page.wait_for_timeout(1200)
    page.screenshot(path=f"{SHOTS}/graph.png"); check("graph canvas renders", True)
    page.click("button:has-text('List')"); page.wait_for_selector("table.data-table")
    page.click("button.link-button:has-text('Broken object-level')"); page.wait_for_selector("text=Connections")
    check("graph list select shows node panel", page.locator("text=Add relationship").count() > 0)
    page.click("button:has-text('Add relationship')"); page.wait_for_selector("role=dialog")
    page.screenshot(path=f"{SHOTS}/graph-link-modal.png"); page.keyboard.press("Escape")
    check("modal closes on Escape", page.locator("role=dialog").count() == 0)

    # create asset
    page.goto(BASE + "/assets"); page.click("button:has-text('New asset')"); page.wait_for_selector("role=dialog")
    page.click(SUBMIT); page.wait_for_timeout(600)
    check("empty asset form shows validation error", page.locator("role=dialog").count() == 1)
    page.fill("role=dialog >> input >> nth=0", "e2e-asset.example.test")
    page.click(SUBMIT)
    page.wait_for_url("**/assets/*", timeout=6000); page.wait_for_selector("h1:has-text('e2e-asset.example.test')", timeout=6000); check("asset created and opened", True)
    page.click("button:has-text('Delete')"); page.wait_for_selector("role=dialog")
    if page.locator("[role=dialog] input").count(): page.fill("[role=dialog] input", "e2e-asset.example.test")
    page.click("[role=dialog] button.danger")
    page.wait_for_url("**/assets", timeout=6000); page.wait_for_selector("text=shop.example.test"); page.wait_for_function("!document.body.innerText.includes('e2e-asset.example.test')", timeout=6000); check("asset deleted with typed confirmation", True)

    # report preview + export
    page.goto(BASE + "/reports"); page.click("text=Draft report"); page.wait_for_selector("text=Preview")
    page.click("role=tab[name='Preview']"); page.wait_for_selector("iframe.report-frame", timeout=8000); page.wait_for_timeout(800)
    fr = page.locator("iframe.report-frame")
    check("report preview iframe is fully sandboxed", fr.get_attribute("sandbox") == "")
    page.screenshot(path=f"{SHOTS}/report.png")
    with page.expect_download() as d:
        page.click("button:has-text('HTML')")
    check("HTML export downloads", d.value.suggested_filename.endswith(".html"), d.value.suggested_filename)

    with page.expect_download() as d:
        page.click("button:has-text('PDF')")
    pdf_path = d.value.path()
    check("PDF export downloads a real PDF", d.value.suggested_filename.endswith(".pdf") and open(pdf_path, "rb").read(5) == b"%PDF-", d.value.suggested_filename)

    # Nmap import: preview saves nothing, confirm saves
    sample = os.path.join(os.path.dirname(__file__), "..", "backend", "tests", "fixtures", "nmap_sample.xml")
    page.goto(BASE + "/assets"); page.click("button:has-text('Import Nmap')"); page.wait_for_selector("role=dialog")
    page.click(SUBMIT); page.wait_for_timeout(500)
    check("import without a file shows an error", page.locator("[role=dialog] [role=alert], [role=dialog] .form-error").count() > 0)
    page.set_input_files("[role=dialog] input[type=file]", sample); page.click(SUBMIT)
    page.wait_for_selector("text=/new host/", timeout=8000); page.screenshot(path=f"{SHOTS}/nmap-preview.png")
    check("import preview lists hosts", page.locator("text=web-01.example.test").count() > 0 and page.locator("text=192.0.2.11").count() > 0)
    page.keyboard.press("Escape"); page.wait_for_timeout(300)
    check("closing the preview saved nothing", page.locator("text=192.0.2.11").count() == 0)
    page.click("button:has-text('Import Nmap')"); page.wait_for_selector("role=dialog")
    page.set_input_files("[role=dialog] input[type=file]", sample); page.click(SUBMIT); page.wait_for_selector("text=/new host/", timeout=8000)
    page.click("[role=dialog] button.primary:has-text('Import now')")
    page.wait_for_selector("text=192.0.2.11", timeout=8000); page.screenshot(path=f"{SHOTS}/nmap-imported.png")
    check("confirmed import creates assets", True)

    # responsive
    for w, h in [(390, 800), (820, 1000)]:
        page.set_viewport_size({"width": w, "height": h}); page.goto(BASE + "/findings"); page.wait_for_timeout(700)
        sw = page.evaluate("document.documentElement.scrollWidth"); check(f"no horizontal scroll at {w}px", sw <= w + 1, f"scrollWidth={sw}")
        page.screenshot(path=f"{SHOTS}/mobile-{w}.png")
    page.set_viewport_size({"width": 1440, "height": 900})

    # backend down -> honest error, no mock data
    ctx.route("**/api/v1/**", lambda r: r.abort())
    page.goto(BASE + "/findings"); page.wait_for_timeout(2500)
    txt = page.inner_text("body")
    check("backend down shows error, not data", ("Broken object-level" not in txt) and ("could not" in txt.lower() or "unable" in txt.lower() or "reach" in txt.lower()), txt[:120].replace("\n", " "))
    b.close()

real = [e for e in errors if "Failed to load resource" not in e and "net::ERR" not in e]
print("console errors (excluding deliberate network aborts):", real[:5])
print(f"{sum(ok for _, ok in results)}/{len(results)} checks passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
