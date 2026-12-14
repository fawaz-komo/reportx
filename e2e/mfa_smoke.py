"""Headless smoke test of two-factor sign-in against a running dev stack (registration must be open).

Usage: python e2e/mfa_smoke.py [shots_dir]
Env: BASE_URL (default http://127.0.0.1:5173), CHROME_CHANNEL=chrome to use an installed Chrome instead of
Playwright's bundled Chromium. Creates a fresh account each run.
"""
import base64, hashlib, hmac, os, re, struct, sys, time, uuid
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5173")
SHOTS = sys.argv[1] if len(sys.argv) > 1 else "/tmp/reportx-shots"
EMAIL = f"mfa-{uuid.uuid4().hex[:8]}@example.com"
PW = "a long smoke-test passphrase"
os.makedirs(SHOTS, exist_ok=True)
errors, results = [], []


def check(name, ok, extra=""):
    results.append((name, ok)); print(("PASS " if ok else "FAIL ") + name + (f" - {extra}" if extra else ""))


def visible(locator, timeout=5000) -> bool:
    try:
        locator.first.wait_for(state="visible", timeout=timeout)
        return True
    except Exception:
        return False


def totp(secret: str, offset: int = 0) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", int(time.time() // 30) + offset), hashlib.sha1).digest()
    o = digest[-1] & 0x0F
    return str((struct.unpack(">I", digest[o:o + 4])[0] & 0x7FFFFFFF) % 1_000_000).zfill(6)


def sign_in(page):
    page.goto(BASE + "/login")
    page.fill("input[type=email]", EMAIL); page.fill("input[type=password]", PW); page.click("button[type=submit]")


def sign_out(page):
    page.evaluate("sessionStorage.clear()")


with sync_playwright() as p:
    channel = os.environ.get("CHROME_CHANNEL")
    b = p.chromium.launch(channel=channel) if channel else p.chromium.launch()
    page = b.new_context(viewport={"width": 1280, "height": 900}).new_page()
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "status of 4" not in m.text else None)
    page.on("pageerror", lambda e: errors.append(str(e)))

    page.goto(BASE + "/login"); page.click("text=Create an account")
    page.fill("input[autocomplete=name]", "MFA Smoke"); page.fill("input[type=email]", EMAIL); page.fill("input[type=password]", PW)
    page.click("button[type=submit]"); page.wait_for_url(BASE + "/", timeout=8000)
    check("register", True)

    page.goto(BASE + "/settings"); page.wait_for_selector("text=Set up two-factor authentication")
    card = page.locator("section.content-card", has_text="Two-factor authentication")
    card.locator("input[type=password]").fill("wrong password")
    card.locator("button:has-text('Set up two-factor authentication')").click()
    check("setup rejects wrong password", visible(card.locator("text=Password is incorrect")))
    card.locator("input[type=password]").fill(PW)
    card.locator("button:has-text('Set up two-factor authentication')").click()
    page.wait_for_selector("img.mfa-qr"); page.wait_for_timeout(300)
    check("QR code renders", page.eval_on_selector("img.mfa-qr", "i => i.complete && i.naturalWidth > 0"))
    page.screenshot(path=f"{SHOTS}/mfa-setup.png", full_page=True)
    secret = page.inner_text("code.mfa-secret").replace(" ", "")
    card.locator("input[autocomplete=one-time-code]").fill(totp(secret))
    card.locator("button:has-text('Turn on')").click()
    page.wait_for_selector("ul.mfa-codes code")
    codes = [c.strip() for c in page.locator("ul.mfa-codes code").all_inner_texts()]
    check("ten recovery codes shown", len(codes) == 10 and all(re.fullmatch(r"[a-z2-9]{5}-[a-z2-9]{5}", c) for c in codes), str(codes[:2]))
    page.screenshot(path=f"{SHOTS}/mfa-codes.png", full_page=True)
    page.click("button:has-text('I have saved these codes')")
    check("settings shows it is on", visible(page.locator("text=/On since/")))

    sign_out(page); sign_in(page)
    page.wait_for_selector("text=Authentication code", timeout=8000)
    check("password sign-in asks for a code", True)
    page.screenshot(path=f"{SHOTS}/mfa-prompt.png")
    page.fill("input[autocomplete=one-time-code]", "000000" if totp(secret, 1) != "000000" else "111111")
    page.click("button:has-text('Verify')")
    check("wrong code shows an error", visible(page.locator("text=/not valid/")))
    page.fill("input[autocomplete=one-time-code]", totp(secret, 1))  # the current step was spent turning it on
    page.click("button:has-text('Verify')"); page.wait_for_url(BASE + "/", timeout=8000)
    check("authenticator code signs in", True)

    sign_out(page); sign_in(page)
    page.click("text=Use a recovery code"); page.fill("input[autocomplete=one-time-code]", codes[0].upper())
    page.click("button:has-text('Verify')"); page.wait_for_url(BASE + "/", timeout=8000)
    check("recovery code signs in", True)

    page.goto(BASE + "/settings"); page.wait_for_selector("text=Recovery codes left")
    check("one recovery code used", page.locator("text=9 of 10").count() == 1)
    card = page.locator("section.content-card", has_text="Two-factor authentication")
    card.locator("button:has-text('Turn off')").click()
    card.locator("input[type=password]").fill(PW); card.locator("input[autocomplete=one-time-code]").fill(codes[1])
    card.locator("button:has-text('Turn off two-factor authentication')").click()
    check("turned off", visible(card.locator("text=Set up two-factor authentication")))

    sign_out(page); sign_in(page); page.wait_for_url(BASE + "/", timeout=8000)
    check("password alone signs in again", True)
    check("no console errors", not errors, "; ".join(errors[:3]))
    b.close()

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
sys.exit(1 if failed else 0)
