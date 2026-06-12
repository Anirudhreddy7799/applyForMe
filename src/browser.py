"""Shared browser/page factory with stealth settings."""
import asyncio
import random
from pathlib import Path
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

try:
    from playwright_stealth import Stealth
    _STEALTH = Stealth()
    _HAS_STEALTH = True
except ImportError:
    _HAS_STEALTH = False

SCREENSHOT_DIR = Path(__file__).parent.parent / "screenshots"
SCREENSHOT_DIR.mkdir(exist_ok=True)


async def new_context(
    playwright,
    headless: bool = True,
    storage_state: str = None,
) -> BrowserContext:
    browser = await playwright.chromium.launch(
        headless=headless,
        args=[
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
            "--window-size=1366,768",
        ],
    )
    kwargs = dict(
        viewport={"width": 1366, "height": 768},
        user_agent=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        locale="en-US",
        timezone_id="America/Chicago",
        permissions=["geolocation"],
        geolocation={"latitude": 32.7767, "longitude": -96.7970},  # Dallas
    )
    if storage_state:
        kwargs["storage_state"] = storage_state
    context = await browser.new_context(**kwargs)

    # Apply playwright-stealth init scripts at context level so every page gets them.
    # Falls back to basic manual overrides if stealth isn't installed.
    if _HAS_STEALTH:
        # Get the combined stealth script payload and register it for all pages
        try:
            # playwright-stealth 2.x: register via add_init_script on context
            for script in _STEALTH._evasion_scripts:
                try:
                    await context.add_init_script(script.content if hasattr(script, 'content') else str(script))
                except Exception:
                    pass
        except Exception:
            pass
        # Always keep the manual overrides as a fallback
    await context.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
        Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3,4,5] });
        window.chrome = { runtime: {} };
    """)
    return context


async def apply_stealth(page) -> None:
    """Apply playwright-stealth to a page. Creates a fresh instance to avoid state tracking conflicts."""
    if _HAS_STEALTH:
        try:
            await Stealth().apply_stealth_async(page)
        except Exception:
            pass


async def human_delay(min_s: float = 1.5, max_s: float = 4.0):
    await asyncio.sleep(random.uniform(min_s, max_s))


async def human_type(page: Page, selector: str, text: str):
    """Type like a human — random delays between keystrokes."""
    await page.click(selector)
    await page.fill(selector, "")  # clear first
    for char in text:
        await page.type(selector, char, delay=random.randint(40, 120))


async def safe_screenshot(page: Page, name: str):
    try:
        path = SCREENSHOT_DIR / f"{name}.png"
        await page.screenshot(path=str(path), full_page=True)
    except Exception:
        pass


async def wait_and_click(page: Page, selector: str, timeout: int = 10000):
    await page.wait_for_selector(selector, timeout=timeout)
    await human_delay(0.5, 1.2)
    await page.click(selector)


async def scroll_page(page: Page):
    """Scroll down slowly to trigger lazy-loaded content."""
    for _ in range(3):
        await page.mouse.wheel(0, random.randint(300, 600))
        await asyncio.sleep(random.uniform(0.4, 0.8))
