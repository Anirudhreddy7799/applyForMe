"""Indeed scraper — targets contract postings with C2C language."""
import hashlib
import logging
from typing import List, Dict
from urllib.parse import quote_plus

from ..browser import human_delay, safe_screenshot, scroll_page
from ..session_manager import session_exists, session_path, auto_refresh_session
from .base import BaseScraper

log = logging.getLogger(__name__)

INDEED_BASE = "https://www.indeed.com"


class IndeedScraper(BaseScraper):

    def __init__(self, context, cfg):
        super().__init__(context, cfg)
        self.portal_name = "indeed"

    async def login(self) -> bool:
        """For OTP portals, 'login' just verifies the saved session is working."""
        creds = self.cfg["portals"]["indeed"]

        if creds.get("auth_method") == "otp":
            if not session_exists("indeed"):
                log.error(
                    "Indeed requires a saved session. Run:\n"
                    "  python main.py --save-session indeed\n"
                    "Then log in with your email OTP in the browser window that opens."
                )
                return False
            # Verify session works by hitting the homepage
            page = await self.context.new_page()
            try:
                await page.goto(INDEED_BASE, wait_until="domcontentloaded")
                await human_delay(1, 2)
                content = await page.content()
                # If we see a sign-in prompt, session is expired
                if "sign in" in content.lower() and "my jobs" not in content.lower():
                    log.warning("Indeed session expired — attempting auto-refresh via Gmail OTP...")
                    await page.close()
                    refreshed = await auto_refresh_session("indeed", self.cfg)
                    if refreshed:
                        log.info("Indeed: session auto-refreshed successfully")
                        return True
                    log.error(
                        "Indeed auto-refresh failed. Re-run manually:\n"
                        "  python main.py --save-session indeed"
                    )
                    return False
                log.info("Indeed: session valid")
                return True
            except Exception as e:
                log.error(f"Indeed session check error: {e}")
                return False
            finally:
                await page.close()

        # Fallback: password login (not used for OTP accounts)
        page = await self.context.new_page()
        try:
            await page.goto("https://secure.indeed.com/account/login", wait_until="domcontentloaded")
            await human_delay(2, 3)
            email_sel = 'input[name="__email"]'
            if await page.query_selector(email_sel):
                await page.fill(email_sel, creds["username"])
                await page.click('button[type="submit"]')
                await human_delay(1, 2)
            pw_sel = 'input[name="__password"]'
            if await page.query_selector(pw_sel):
                await page.fill(pw_sel, creds["password"])
                await page.click('button[type="submit"]')
            await page.wait_for_load_state("networkidle", timeout=15000)
            if "indeed.com" in page.url and "login" not in page.url:
                log.info("Indeed: login successful")
                return True
            await safe_screenshot(page, "indeed_login_fail")
            return False
        except Exception as e:
            log.error(f"Indeed login error: {e}")
            return False
        finally:
            await page.close()

    async def search_jobs(self, query: str, profile: str) -> List[Dict]:
        page = await self.context.new_page()
        jobs = []
        try:
            encoded = quote_plus(query)
            # jt=contract = contract type, remotejob=1 = remote
            url = (
                f"{INDEED_BASE}/jobs?q={encoded}&jt=contract"
                f"&l=United+States&sort=date&limit=20"
            )
            await page.goto(url, wait_until="domcontentloaded")
            await human_delay(2, 4)
            await scroll_page(page)

            cards = await page.query_selector_all("div.job_seen_beacon")
            log.info(f"Indeed: {len(cards)} cards for '{query}'")

            for card in cards[:15]:
                try:
                    title_el = await card.query_selector("h2.jobTitle span[title]")
                    if not title_el:
                        title_el = await card.query_selector("h2.jobTitle a")
                    title = await title_el.get_attribute("title") if title_el else ""
                    if not title:
                        title = await title_el.inner_text() if title_el else ""

                    link_el = await card.query_selector("h2.jobTitle a")
                    href = await link_el.get_attribute("href") if link_el else ""

                    company_el = await card.query_selector('[data-testid="company-name"]')
                    company = await company_el.inner_text() if company_el else ""

                    loc_el = await card.query_selector('[data-testid="text-location"]')
                    location = await loc_el.inner_text() if loc_el else ""

                    pay_el = await card.query_selector('[data-testid="attribute_snippet_testid"]')
                    pay_info = await pay_el.inner_text() if pay_el else ""

                    # Extract job ID from href
                    job_id = ""
                    if href and "jk=" in href:
                        job_id = href.split("jk=")[1].split("&")[0]
                    if not job_id:
                        job_id = hashlib.md5((title + company).encode()).hexdigest()[:12]

                    job_url = f"{INDEED_BASE}/viewjob?jk={job_id}" if job_id else f"{INDEED_BASE}{href}"

                    # Click to get description
                    desc = ""
                    try:
                        if link_el:
                            await link_el.click()
                            await human_delay(1.5, 3)
                            desc_el = await page.query_selector("#jobDescriptionText")
                            desc = await desc_el.inner_text() if desc_el else ""
                    except Exception:
                        pass

                    # Check for Indeed Easy Apply button
                    is_indeed_apply = "indeedapply" in href.lower() if href else False

                    jobs.append({
                        "job_id": f"indeed_{job_id}",
                        "portal": "indeed",
                        "profile": profile,
                        "title": title.strip(),
                        "company": company.strip(),
                        "location": location.strip(),
                        "pay_info": pay_info.strip(),
                        "description": desc.strip(),
                        "job_url": job_url,
                        "apply_url": job_url,
                        "is_easy_apply": is_indeed_apply,
                    })
                except Exception as ex:
                    log.debug(f"Indeed card parse error: {ex}")
                    continue

        except Exception as e:
            log.error(f"Indeed search error for '{query}': {e}")
            await safe_screenshot(page, "indeed_search_error")
        finally:
            await page.close()
        return jobs
