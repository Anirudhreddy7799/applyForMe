"""LinkedIn Jobs scraper — targets Easy Apply contract roles."""
import asyncio
import hashlib
import logging
from typing import List, Dict

from ..browser import human_delay, safe_screenshot, human_type, scroll_page
from .base import BaseScraper

log = logging.getLogger(__name__)

LI_BASE = "https://www.linkedin.com"


class LinkedInScraper(BaseScraper):

    def __init__(self, context, cfg):
        super().__init__(context, cfg)
        self.portal_name = "linkedin"

    async def login(self) -> bool:
        creds = self.cfg["portals"]["linkedin"]
        page = await self.context.new_page()
        try:
            await page.goto(f"{LI_BASE}/login", wait_until="domcontentloaded")
            await human_delay(2, 3)

            await human_type(page, '#username', creds["username"])
            await human_delay(0.5, 1.2)
            await human_type(page, '#password', creds["password"])
            await human_delay(0.5, 1)
            await page.click('button[type="submit"]')
            await page.wait_for_load_state("networkidle", timeout=20000)

            if "feed" in page.url or "mynetwork" in page.url or "jobs" in page.url:
                log.info("LinkedIn: login successful")
                return True

            # Check for CAPTCHA or verification
            if "checkpoint" in page.url or "challenge" in page.url:
                log.warning("LinkedIn: security challenge detected — manual action needed")
                await safe_screenshot(page, "linkedin_checkpoint")
                # Wait up to 60s for user to solve manually
                await asyncio.sleep(60)
                if "feed" in page.url or "jobs" in page.url:
                    return True

            log.warning("LinkedIn: login uncertain")
            await safe_screenshot(page, "linkedin_login_fail")
            return False
        except Exception as e:
            log.error(f"LinkedIn login error: {e}")
            return False
        finally:
            await page.close()

    async def search_jobs(self, query: str, profile: str) -> List[Dict]:
        """Search LinkedIn Jobs and collect Easy Apply contract postings."""
        page = await self.context.new_page()
        jobs = []
        try:
            # LinkedIn job search URL with filters
            # f_JT=C = Contract, f_AL=true = Easy Apply
            encoded_query = query.replace(" ", "%20")
            url = (
                f"{LI_BASE}/jobs/search/?keywords={encoded_query}"
                f"&f_JT=C&f_AL=true&f_WT=2"  # Contract, Easy Apply, Remote
                f"&sortBy=DD"  # Most recent
            )
            await page.goto(url, wait_until="domcontentloaded")
            await human_delay(2, 4)
            await scroll_page(page)

            # Collect job cards
            cards = await page.query_selector_all("li.jobs-search-results__list-item")
            log.info(f"LinkedIn: {len(cards)} cards for '{query}'")

            for card in cards[:15]:
                try:
                    title_el = await card.query_selector("a.job-card-list__title")
                    if not title_el:
                        title_el = await card.query_selector("a[data-control-name='job_card_title']")
                    title = await title_el.inner_text() if title_el else ""
                    href = await title_el.get_attribute("href") if title_el else ""

                    company_el = await card.query_selector(".job-card-container__company-name")
                    company = await company_el.inner_text() if company_el else ""

                    loc_el = await card.query_selector(".job-card-container__metadata-item")
                    location = await loc_el.inner_text() if loc_el else ""

                    # Get job ID from href
                    job_id = ""
                    if href:
                        parts = [p for p in href.split("/") if p.isdigit()]
                        job_id = parts[0] if parts else ""
                    if not job_id:
                        job_id = hashlib.md5((title + company).encode()).hexdigest()[:12]

                    job_url = f"{LI_BASE}/jobs/view/{job_id}/" if job_id.isdigit() else href

                    # Fetch job description by clicking
                    desc = ""
                    pay_info = ""
                    try:
                        await title_el.click()
                        await human_delay(1.5, 3)
                        desc_el = await page.query_selector(".jobs-description__content")
                        desc = await desc_el.inner_text() if desc_el else ""
                        pay_el = await page.query_selector(".compensation__salary")
                        pay_info = await pay_el.inner_text() if pay_el else ""
                    except Exception:
                        pass

                    jobs.append({
                        "job_id": f"li_{job_id}",
                        "portal": "linkedin",
                        "profile": profile,
                        "title": title.strip(),
                        "company": company.strip(),
                        "location": location.strip(),
                        "pay_info": pay_info.strip(),
                        "description": desc.strip(),
                        "job_url": job_url,
                        "apply_url": job_url,
                        "is_easy_apply": True,
                    })
                except Exception as ex:
                    log.debug(f"LinkedIn card parse error: {ex}")
                    continue

        except Exception as e:
            log.error(f"LinkedIn search error for '{query}': {e}")
            await safe_screenshot(page, f"linkedin_search_error")
        finally:
            await page.close()
        return jobs
