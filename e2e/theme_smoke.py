"""Browser test of light/dark theme behaviour against the dev stack with demo data. Usage: DEMO_PASSWORD=... python e2e/theme_smoke.py"""
import os
from playwright.sync_api import sync_playwright
BASE="http://127.0.0.1:5173"; res=[]
def chk(n,ok): res.append(ok); print(("PASS " if ok else "FAIL ")+n)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path="/opt/pw-browsers/chromium",args=["--no-sandbox"])
    for scheme in ("dark","light"):
        ctx=b.new_context(color_scheme=scheme); pg=ctx.new_page(); t=lambda: pg.evaluate("document.documentElement.dataset.theme")
        pg.goto(BASE+"/login"); pg.wait_for_selector("text=Sign in")
        chk(f"first visit follows the device ({scheme})", t()==scheme)
        pg.fill("input[type=email]","demo@reportx.example"); pg.fill("input[type=password]",os.environ["DEMO_PASSWORD"]); pg.click("button[type=submit]"); pg.wait_for_selector("text=/Overview/")
        other="light" if scheme=="dark" else "dark"
        pg.click("button.theme-toggle"); chk(f"toggle switches to {other}", t()==other)
        pg.reload(); pg.wait_for_selector("text=/Overview/"); chk("choice survives reload", t()==other)
        bg=pg.evaluate("getComputedStyle(document.body).backgroundColor"); chk(f"page background really changed ({bg})", (bg!="rgb(11, 14, 19)") if other=="light" else (bg=="rgb(11, 14, 19)"))
        pg.goto(BASE+"/settings"); pg.wait_for_selector("text=Appearance"); pg.click("text=Match my device"); chk("'Match my device' returns to the device theme", t()==scheme)
        ctx.close()
    b.close()
import sys; sys.exit(0 if all(res) else 1)
