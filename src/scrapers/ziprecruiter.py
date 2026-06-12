"""ZipRecruiter scraper — 1-Click Apply contract roles."""
import hashlib
import logging
from typing import List, Dict
from urllib.parse import quote_plus

from ..browser import human_delay, safe_screenshot, scroll_page
from ..session_manager import session_exists, session_path, auto_refresh_session
from .base import BaseScraper

log = logging.getLogger(__name__)

ZIP_BASE = "https://www.ziprecruiter.com"


class ZipRecruiterScraper(BaseScraper):

    def __init__(self, context, cfg):
        super().__init__(context, cfg)
        self.portal_name = "ziprecruiter"

    async def login(self) -> bool:
        creds = self.cfg["portals"]["ziprecruiter"]

        if creds.get("auth_method") == "otp":
            if not session_exists("ziprecruiter"):
                log.error(
                    "ZipRecruiter requires a saved session. Run:\n"
                    "  python main.py --save-session ziprecruiter\n"
                    "Then log in with your email OTP in the browser window that opens."
                )
                return False
            page = await self.context.new_page()
            try:
                await page.goto(ZIP_BASE, wait_until="domcontentloaded")
                await human_delay(1, 2)
                content = await page.content()
                if "log in" in content.lower() and "dashboard" not in page.url:
                    log.warning("ZipRecruiter session expired — attempting auto-refresh via Gmail OTP...")
                    await page.close()
                    refreshed = await auto_refresh_session("ziprecruiter", self.cfg)
                    if refreshed:
                        log.info("ZipRecruiter: session auto-refreshed successfully")
                        return True
                    log.error(
                        "ZipRecruiter auto-refresh failed. Re-run manually:\n"
                        "  python main.py --save-session ziprecruiter"
                    )
                    return False
                log.info("ZipRecruiter: session valid")
                return True
            except Exception as e:
                log.error(f"ZipRecruiter session check error: {e}")
                return False
            finally:
                await page.close()

        # Fallback: password login
        page = await self.context.new_page()
        try:
            await page.goto(f"{ZIP_BASE}/login", wait_until="domcontentloaded")
            await human_delay(2, 3)
            await page.fill('input[name="email"]', creds["username"])
            await human_delay(0.4, 0.8)
            await page.fill('input[name="password"]', creds["password"])
            await human_delay(0.3, 0.7)
            await page.click('button[type="submit"]')
            await page.wait_for_load_state("networkidle", timeout=15000)
            if "dashboard" in page.url or "candidate" in page.url:
                log.info("ZipRecruiter: login successful")
                return True
            await safe_screenshot(page, "zip_login_fail")
            return False
        except Exception as e:
            log.error(f"ZipRecruiter login error: {e}")
            return False
        finally:
            await page.close()

    async def search_jobs(self, query: str, profile: str) -> List[Dict]:
        page = await self.context.new_page()
        jobs = []
        try:
            encoded = quote_plus(query)
            url = (
                f"{ZIP_BASE}/jobs?search={encoded}"
                f"&location=United+States&radius=25"
                f"&days=7&employment_type=contract_work"
            )
            await page.goto(url, wait_until="domcontentloaded")
            await human_delay(2, 4)
            await scroll_page(page)

            cards = await page.query_selector_all("article.job_content")
            if not cards:
                cards = await page.query_selector_all("[data-testid='job-card']")
            log.info(f"ZipRecruiter: {len(cards)} cards for '{query}'")

            for card in cards[:15]:
                try:
                    title_el = await card.query_selector("h2.title a, a[data-testid='job-title']")
                    title = await title_el.inner_text() if title_el else ""
                    href = await title_el.get_attribute("href") if title_el else ""

                    company_el = await card.query_selector(
                        "a.company_name, [data-testid='job-company']"
                    )
                    company = await company_el.inner_text() if company_el else ""

                    loc_el = await card.query_selector(
                        "a.location, [data-testid='job-location']"
                    )
                    location = await loc_el.inner_text() if loc_el else ""

                    pay_el = await card.query_selector(".salary_snippet, [data-testid='job-salary']")
                    pay_info = await pay_el.inner_text() if pay_el else ""

                    job_id = hashlib.md5((title + company).encode()).hexdigest()[:12]
                    if href:
                        # Extract from URL
                        parts = [p for p in href.split("/") if len(p) > 10 and "-" in p]
                        if parts:
                            job_id = parts[-1].split("?")[0]

                    job_url = href if href.startswith("http") else f"{ZIP_BASE}{href}"

                    # Get description
                    desc = ""
                    try:
                        desc_el = await card.query_selector(".job_description, [data-testid='job-description']")
                        desc = await desc_el.inner_text() if desc_el else ""
                    except Exception:
                        pass

                    jobs.append({
                        "job_id": f"zip_{job_id}",
                        "portal": "ziprecruiter",
                        "profile": profile,
                        "title": title.strip(),
                        "company": company.strip(),
                        "location": location.strip(),
                        "pay_info": pay_info.strip(),
                        "description": desc.strip(),
                        "job_url": job_url,
                        "apply_url": job_url,
                        "is_easy_apply": True,  # ZipRecruiter is mostly 1-click
                    })
                except Exception as ex:
                    log.debug(f"ZipRecruiter card parse error: {ex}")
                    continue

        except Exception as e:
            log.error(f"ZipRecruiter search error for '{query}': {e}")
            await safe_screenshot(page, "zip_search_error")
        finally:
            await page.close()
        return jobs
