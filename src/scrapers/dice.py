"""Dice.com scraper — best portal for C2C IT contractor roles."""
import json
import asyncio
import logging
import hashlib
from typing import List, Dict

from ..browser import human_delay, safe_screenshot, scroll_page
from .base import BaseScraper

log = logging.getLogger(__name__)

DICE_BASE = "https://www.dice.com"
DICE_API  = "https://job-search-api.svc.dhigroupinc.com/v1/dice/jobs/search"


class DiceScraper(BaseScraper):

    def __init__(self, context, cfg):
        super().__init__(context, cfg)
        self.portal_name = "dice"
        self._logged_in = False

    async def login(self) -> bool:
        creds = self.cfg["portals"]["dice"]
        page = await self.context.new_page()
        try:
            await page.goto(f"{DICE_BASE}/dashboard/login", wait_until="domcontentloaded")
            await human_delay(2, 4)

            # Step 1: email
            await page.wait_for_selector('input[name="email"]', timeout=15000)
            await page.fill('input[name="email"]', creds["username"])
            await human_delay(0.6, 1.2)

            # Click first "Sign In" / "Continue" button
            await page.click('button[type="submit"]')
            await human_delay(2, 3)

            # Step 2: wait for password page (/dashboard/login/password)
            pw_el = None
            for _ in range(15):
                pw_el = await page.query_selector('input[type="password"]')
                if pw_el and await pw_el.is_visible():
                    break
                await asyncio.sleep(1)

            if not pw_el:
                log.warning(f"Dice: password field not found, URL={page.url}")
                await safe_screenshot(page, "dice_no_pw_field")
                return False

            await pw_el.fill(creds["password"])
            await human_delay(0.5, 1)

            # Submit password
            await page.click('button[type="submit"]')

            # Wait for navigation away from login flow
            try:
                await page.wait_for_url(
                    lambda url: "/login" not in url,
                    timeout=20000,
                )
            except Exception:
                pass

            await human_delay(1, 2)
            final_url = page.url
            log.debug(f"Dice: post-login URL={final_url}")

            if "/login" not in final_url and "dice.com" in final_url:
                log.info("Dice: login successful")
                self._logged_in = True
                return True

            await safe_screenshot(page, "dice_login_fail")
            log.warning(f"Dice: login failed, URL={final_url}")
            return False
        except Exception as e:
            log.error(f"Dice login error: {e}")
            await safe_screenshot(page, "dice_login_error")
            return False
        finally:
            await page.close()

    async def search_jobs(self, query: str, profile: str) -> List[Dict]:
        """Scrape Dice search results page (logged-in session)."""
        page = await self.context.new_page()
        jobs = []
        try:
            jobs = await self._scrape_search_page(page, query, profile)
        except Exception as e:
            log.error(f"Dice search error for '{query}': {e}")
        finally:
            await page.close()
        return jobs

    def _parse_job(self, hit: dict, profile: str) -> Dict:
        """Parse a Dice API job result into our standard format."""
        try:
            pay_info = hit.get("pay", "") or ""
            if isinstance(pay_info, dict):
                pay_info = f"${pay_info.get('min','')}-${pay_info.get('max','')} {pay_info.get('type','')}"

            # Build unique ID
            job_id = hit.get("id") or hashlib.md5(
                (hit.get("title","") + hit.get("company","")).encode()
            ).hexdigest()[:12]

            return {
                "job_id": f"dice_{job_id}",
                "portal": "dice",
                "profile": profile,
                "title": hit.get("title", ""),
                "company": hit.get("company", "") or hit.get("companyName", ""),
                "location": hit.get("location", "") or hit.get("locationCity", ""),
                "pay_info": pay_info,
                "employment_type": hit.get("employmentType", ""),
                "description": hit.get("description", "") or hit.get("descriptionFragment", ""),
                "job_url": f"{DICE_BASE}/job-detail/{job_id}",
                "posted_date": hit.get("postedDate", ""),
                "apply_url": hit.get("applyUrl", ""),
                "is_easy_apply": bool(hit.get("easyApply")),
            }
        except Exception as e:
            log.debug(f"Dice parse error: {e}")
            return None

    async def _scrape_search_page(self, page, query: str, profile: str) -> List[Dict]:
        """Scrape Dice search results via job-detail link extraction."""
        jobs = []
        try:
            url = (
                f"{DICE_BASE}/jobs?q={query.replace(' ', '+')}"
                f"&filters.employmentType=CONTRACTS&countryCode=US&radius=30&page=1"
            )
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await human_delay(3, 5)

            # Wait for at least one job link to appear (JS-rendered SPA)
            try:
                await page.wait_for_selector('a[href*="/job-detail/"]', timeout=15000)
            except Exception:
                await safe_screenshot(page, f"dice_no_jobs_{query[:15].replace(' ','_')}")
                log.info(f"Dice: no job results for '{query}'")
                return []

            # Extract all job data in one JS call
            raw_jobs = await page.evaluate("""() => {
                const seen = new Set();
                const results = [];

                document.querySelectorAll('a[href*="/job-detail/"]').forEach(a => {
                    const href = a.href;
                    if (seen.has(href)) return;
                    const text = (a.innerText || '').trim();
                    // Skip buttons — real title links have job title text
                    const skip = ['Apply Now','Easy Apply','','Quick Apply','See details'];
                    if (skip.includes(text) || text.length < 5) return;
                    seen.add(href);

                    // Walk up to find the card container (usually 3-5 levels up)
                    let card = a;
                    for (let i = 0; i < 6; i++) {
                        if (!card.parentElement) break;
                        card = card.parentElement;
                        // Stop at a meaningful container
                        const tag = card.tagName.toLowerCase();
                        if (['li','article','section','div'].includes(tag) &&
                            card.querySelectorAll('a[href*="/job-detail/"]').length >= 2) {
                            break;
                        }
                    }

                    const cardText = card.innerText || '';
                    const lines = cardText.split('\\n').map(l => l.trim()).filter(Boolean);

                    // Extract pay — look for $ patterns
                    const payMatch = cardText.match(/\\$[\\d,]+(?:\\.\\d+)?\\s*(?:\\/hr|\\/hour|per\\s*hour|hourly|–|-|to).*?(?=\\n|$)/i);
                    const pay = payMatch ? payMatch[0].trim() : '';

                    // Company is usually the 2nd or 3rd meaningful line
                    const company = lines.length > 1 ? lines[1] : '';

                    // Location — look for city, state pattern
                    const locMatch = cardText.match(/([A-Z][a-z]+(?:\\s[A-Z][a-z]+)*),\\s*[A-Z]{2}(?:\\s+\\d{5})?/);
                    const location = locMatch ? locMatch[0] : '';

                    results.push({
                        href: href,
                        title: text,
                        company: company,
                        location: location,
                        pay_info: pay,
                        card_text: cardText.substring(0, 500),
                    });
                });
                return results;
            }""")

            log.info(f"Dice scrape: {len(raw_jobs)} cards for '{query}'")

            for rj in raw_jobs[:20]:
                try:
                    href = rj["href"]
                    title = rj["title"]
                    company = rj.get("company", "")
                    location = rj.get("location", "")
                    pay_info = rj.get("pay_info", "")
                    card_text = rj.get("card_text", "")

                    # Extract job UUID for ID
                    job_uuid = href.split("/job-detail/")[-1].split("?")[0]
                    job_id = f"dice_{job_uuid[:16]}"

                    jobs.append({
                        "job_id": job_id,
                        "portal": "dice",
                        "profile": profile,
                        "title": title.strip(),
                        "company": company.strip(),
                        "location": location.strip(),
                        "pay_info": pay_info.strip(),
                        "description": card_text,
                        "job_url": href,
                        "is_easy_apply": "Easy Apply" in card_text,
                        "apply_url": href,
                    })
                except Exception as ex:
                    log.debug(f"Dice job parse error: {ex}")
                    continue

        except Exception as e:
            log.error(f"Dice page scrape error: {e}")
            await safe_screenshot(page, "dice_scrape_error")
        return jobs
