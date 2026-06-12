"""
Session persistence for OTP-based portals.

Two modes:
1. Automatic (recommended): configure email.gmail_app_password in config.yaml.
   The bot reads OTPs from Gmail automatically — no human needed.

2. Manual fallback: python main.py --save-session <portal>
   Opens a browser window. You log in, enter OTP from email, browser closes.

Sessions are stored in data/sessions/<portal>_session.json and last 30-90 days.
"""
import asyncio
import json
import logging
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

from playwright.async_api import async_playwright, BrowserContext, Page

log = logging.getLogger(__name__)

# OTP input selectors per portal
PORTAL_OTP_INPUT = {
    "indeed": [
        'input[name="code"]',
        'input[aria-label*="code" i]',
        'input[placeholder*="code" i]',
        'input[type="number"]',
        'input[inputmode="numeric"]',
    ],
    "ziprecruiter": [
        'input[name="code"]',
        'input[aria-label*="code" i]',
        'input[placeholder*="code" i]',
        'input[type="number"]',
        'input[inputmode="numeric"]',
    ],
    "glassdoor": [
        'input[name="code"]',
        'input[name="verificationCode"]',
        'input[aria-label*="code" i]',
        'input[placeholder*="code" i]',
        'input[type="number"]',
        'input[inputmode="numeric"]',
    ],
}

SESSION_DIR = Path(__file__).parent.parent / "data" / "sessions"
SESSION_DIR.mkdir(parents=True, exist_ok=True)

# Portal-specific login URLs and success indicators
PORTAL_CONFIG = {
    "indeed": {
        "login_url": "https://secure.indeed.com/account/login",
        "success_check": lambda url: "indeed.com" in url and "login" not in url and "signin" not in url,
        "success_element": '[aria-label="My Jobs"], a[href*="/myjobs"], #jobsNavLink',
    },
    "ziprecruiter": {
        "login_url": "https://www.ziprecruiter.com/login",
        "success_check": lambda url: "ziprecruiter.com" in url and (
            "login" not in url or "success" in url or "dashboard" in url or
            "candidate" in url or "jobs" in url or "home" in url
        ),
        "success_element": '[data-testid="nav-jobs"], a[href*="/candidate"], nav, header[class*="nav"]',
    },
    "linkedin": {
        "login_url": "https://www.linkedin.com/login",
        "success_check": lambda url: "feed" in url or "mynetwork" in url,
        "success_element": '[aria-label="Home"], #global-nav',
    },
    "dice": {
        "login_url": "https://www.dice.com/dashboard/login",
        "success_check": lambda url: "dashboard" in url or ("dice.com" in url and "login" not in url),
        "success_element": 'a[data-cy="nav-profile"]',
    },
    "glassdoor": {
        "login_url": "https://www.glassdoor.com/profile/login_input.htm",
        "success_check": lambda url: "glassdoor.com" in url and (
            "member/home" in url or "Job/index" in url or "jobs.htm" in url or
            "profile" in url or "account/login" not in url.lower()
        ),
        "success_element": '[data-test="site-header-user-menu"], [class*="userNav"], nav[aria-label*="Main"], a[href*="/member/home"]',
    },
    "techfetch": {
        "login_url": "https://www.techfetch.com/login",
        "success_check": lambda url: "techfetch.com" in url and "login" not in url,
        "success_element": 'a[href*="/profile"], a[href*="/dashboard"], .user-menu',
    },
}


def session_path(portal: str) -> Path:
    return SESSION_DIR / f"{portal}_session.json"


def session_exists(portal: str) -> bool:
    p = session_path(portal)
    return p.exists() and p.stat().st_size > 100


def session_age_days(portal: str) -> float:
    """Return age of saved session in days, or 999 if not found."""
    p = session_path(portal)
    if not p.exists():
        return 999.0
    mtime = datetime.fromtimestamp(p.stat().st_mtime)
    return (datetime.now() - mtime).total_seconds() / 86400


async def save_session_interactive(portal: str, cfg: dict):
    """
    Open a real browser window, let the user log in (including OTP),
    detect success, then save the session.
    """
    pcfg = PORTAL_CONFIG.get(portal)
    if not pcfg:
        print(f"No session config for portal: {portal}")
        return

    portal_data = cfg.get("portals", {}).get(portal, {})
    email = portal_data.get("username", "")
    out_path = session_path(portal)

    print(f"\n{'='*60}")
    print(f"  SESSION SETUP — {portal.upper()}")
    print(f"{'='*60}")
    print(f"  A browser window will open.")
    print(f"  Log in to {portal} as: {email}")
    print(f"  Complete any OTP / email verification steps.")
    print(f"  The browser will close automatically once login is detected.")
    print(f"{'='*60}\n")

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=False,
            args=["--window-size=1200,800", "--no-sandbox"],
        )
        context = await browser.new_context(
            viewport={"width": 1200, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        page = await context.new_page()
        await page.goto(pcfg["login_url"], wait_until="domcontentloaded")

        # Pre-fill email if there's an email field
        try:
            await asyncio.sleep(2)
            email_sel = 'input[type="email"], input[name="email"], input[name="__email"]'
            email_el = await page.query_selector(email_sel)
            if email_el and email:
                await email_el.fill(email)
        except Exception:
            pass

        print("  Waiting for you to complete login...")
        print("  (Check your email for the OTP code and enter it in the browser)")

        # Poll until login is detected (up to 10 minutes)
        logged_in = False
        for _ in range(600):  # 600 × 1s = 10 minutes
            await asyncio.sleep(1)
            current_url = page.url

            # Check URL-based success
            if pcfg["success_check"](current_url):
                logged_in = True
                break

            # Check element-based success
            try:
                el = await page.query_selector(pcfg["success_element"])
                if el:
                    logged_in = True
                    break
            except Exception:
                pass

        if logged_in:
            await asyncio.sleep(2)  # let page fully settle
            await context.storage_state(path=str(out_path))
            print(f"\n  Session saved to: {out_path}")
            print(f"  You won't need to log in again until the session expires.")
            log.info(f"Session saved for {portal} → {out_path}")
        else:
            print(f"\n  Timed out waiting for login. Try again.")
            log.warning(f"Session save timed out for {portal}")

        await browser.close()


async def load_session(portal: str, context_factory, cfg: dict):
    """
    Return a BrowserContext loaded with the saved session, or None if no session.
    Caller should fall back to password login if None is returned.
    """
    p = session_path(portal)
    if not p.exists():
        return None

    age = session_age_days(portal)
    if age > 60:
        log.warning(
            f"{portal} session is {age:.0f} days old — may be expired. "
            f"Re-run: python main.py --save-session {portal}"
        )

    log.info(f"Loading saved session for {portal} ({age:.1f} days old)")
    return str(p)  # return path; caller passes to new_context(storage_state=...)


def print_session_status(portals: list):
    """Print a table of current session status."""
    print("\n  Saved Sessions:")
    print(f"  {'Portal':<15} {'Status':<12} {'Age'}")
    print(f"  {'-'*45}")
    for portal in portals:
        if session_exists(portal):
            age = session_age_days(portal)
            status = "VALID" if age < 30 else ("AGING" if age < 60 else "EXPIRED?")
            print(f"  {portal:<15} {status:<12} {age:.0f} days old")
        else:
            print(f"  {portal:<15} {'NOT SAVED':<12} run --save-session {portal}")
    print()


async def auto_refresh_session(portal: str, cfg: dict) -> bool:
    """
    Fully automated session refresh using Gmail OTP.
    Opens a headless browser, triggers the OTP email, reads the code from Gmail,
    enters it, and saves the session.
    Returns True on success.
    """
    from .otp_reader import OTPReader

    pcfg = PORTAL_CONFIG.get(portal)
    if not pcfg:
        log.error(f"No session config for portal: {portal}")
        return False

    otp_reader = OTPReader(cfg)
    portal_data = cfg.get("portals", {}).get(portal, {})
    user_email = portal_data.get("username", "")
    out_path = session_path(portal)

    log.info(f"Auto-refreshing session for {portal} via Gmail OTP...")

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        )
        context = await browser.new_context(
            viewport={"width": 1366, "height": 768},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        page = await context.new_page()

        try:
            await page.goto(pcfg["login_url"], wait_until="domcontentloaded")
            await asyncio.sleep(2)

            # Enter email
            email_sel = 'input[type="email"], input[name="email"], input[name="__email"]'
            email_el = await page.query_selector(email_sel)
            if email_el and user_email:
                await email_el.fill(user_email)
                await asyncio.sleep(0.5)

            # Click continue/sign-in to trigger OTP
            for btn_sel in [
                'button[type="submit"]',
                'button:has-text("Continue")',
                'button:has-text("Sign In")',
                'button:has-text("Send Code")',
            ]:
                try:
                    btn = await page.query_selector(btn_sel)
                    if btn and await btn.is_visible():
                        await btn.click()
                        break
                except Exception:
                    pass

            await asyncio.sleep(2)

            # Record timestamp so OTP reader ignores older emails
            triggered_at = datetime.now(timezone.utc)
            log.info(f"Auto-refresh: OTP email triggered for {portal}, checking Gmail...")

            # Read OTP from Gmail (runs in thread to not block async)
            import concurrent.futures
            loop = asyncio.get_event_loop()
            with concurrent.futures.ThreadPoolExecutor() as pool:
                otp = await loop.run_in_executor(
                    pool,
                    lambda: otp_reader.wait_for_otp(portal, triggered_at)
                )

            if not otp:
                log.error(f"Auto-refresh: no OTP received for {portal}")
                await browser.close()
                return False

            log.info(f"Auto-refresh: got OTP {otp} for {portal}, entering...")

            # Find OTP input field
            otp_input = None
            for sel in PORTAL_OTP_INPUT.get(portal, ['input[type="number"]', 'input[name="code"]']):
                try:
                    el = await page.query_selector(sel)
                    if el and await el.is_visible():
                        otp_input = el
                        break
                except Exception:
                    pass

            # Also try waiting for OTP input to appear (it may load after email submit)
            if not otp_input:
                for sel in ['input[type="number"]', 'input[name="code"]', 'input[inputmode="numeric"]']:
                    try:
                        await page.wait_for_selector(sel, timeout=5000)
                        otp_input = await page.query_selector(sel)
                        if otp_input:
                            break
                    except Exception:
                        pass

            if not otp_input:
                log.error(f"Auto-refresh: OTP input field not found for {portal}")
                await browser.close()
                return False

            await otp_input.fill(otp)
            await asyncio.sleep(0.5)

            # Submit
            for btn_sel in [
                'button[type="submit"]',
                'button:has-text("Verify")',
                'button:has-text("Continue")',
                'button:has-text("Sign In")',
                'button:has-text("Log In")',
            ]:
                try:
                    btn = await page.query_selector(btn_sel)
                    if btn and await btn.is_visible():
                        await btn.click()
                        break
                except Exception:
                    pass

            await asyncio.sleep(3)

            # Check success
            success_check = pcfg["success_check"]
            logged_in = success_check(page.url)
            if not logged_in:
                # Wait a bit more
                for _ in range(10):
                    await asyncio.sleep(1)
                    if success_check(page.url):
                        logged_in = True
                        break

            if logged_in:
                await context.storage_state(path=str(out_path))
                log.info(f"Auto-refresh: session saved for {portal}")
                await browser.close()
                return True
            else:
                log.error(f"Auto-refresh: login not confirmed for {portal}, URL={page.url}")
                await browser.close()
                return False

        except Exception as e:
            log.error(f"Auto-refresh error for {portal}: {e}")
            await browser.close()
            return False
