"""
Glassdoor scraper — OTP-based login, session-persistent.
Searches contract job listings with Easy Apply filter where available.
"""
import hashlib
import logging
from typing import List, Dict
from urllib.parse import quote_plus

from ..browser import human_delay, safe_screenshot, scroll_page
from .base import BaseScraper

log = logging.getLogger(__name__)

GD_BASE = "https://www.glassdoor.com"


class GlassdoorScraper(BaseScraper):

    def __init__(self, context, cfg):
        super().__init__(context, cfg)
        self.portal_name = "glassdoor"

    async def login(self) -> bool:
        page = await self.context.new_page()
        try:
            await page.goto(f"{GD_BASE}/Job/index.htm", wait_until="domcontentloaded")
            await human_delay(2, 3)

            url = page.url.lower()
            title = (await page.title()).lower()

            if "cloudflare" in title or "blocked" in title or "captcha" in title:
                log.warning("Glassdoor: access blocked")
                return False

            if "glassdoor.com" in url:
                if url.endswith("/login") or "/login?" in url:
                    log.warning("Glassdoor: session expired — re-run: python main.py --save-session glassdoor")
                    return False
                log.info(f"Glassdoor: session active (URL={page.url})")
                return True

            log.warning(f"Glassdoor: unexpected URL={page.url}")
            return False
        except Exception as e:
            log.error(f"Glassdoor login check error: {e}")
            return False
        finally:
            await page.close()

    async def _is_blocked(self, page) -> bool:
        try:
            title = (await page.title()).lower()
            if "just a moment" in title or "cloudflare" in title:
                return True
            text = await page.evaluate("() => document.body.innerText.substring(0, 200)")
            return "humans only" in text.lower()
        except Exception:
            return False

    async def search_jobs(self, query: str, profile: str) -> List[Dict]:
        page = await self.context.new_page()
        jobs = []
        try:
            encoded = quote_plus(query)
            url = (
                f"{GD_BASE}/Job/jobs.htm"
                f"?sc.keyword={encoded}"
                f"&employmentType=CONTRACT"
                f"&fromAge=7"
            )
            await page.goto(url, wait_until="domcontentloaded")
            await human_delay(3, 5)

            if await self._is_blocked(page):
                log.warning(
                    f"Glassdoor: search blocked by Cloudflare for '{query}'. "
                    "Job search pages are protected — no results from this IP."
                )
                return jobs

            try:
                dismiss = await page.query_selector(
                    'button[alt="Close"], button[aria-label="Close"], '
                    'span[alt="Close"], .modal_closeIcon'
                )
                if dismiss and await dismiss.is_visible():
                    await dismiss.click()
                    await human_delay(0.5, 1)
            except Exception:
                pass

            await scroll_page(page)

            try:
                await page.wait_for_selector(
                    'a[data-test="job-title"], li[data-brandviews-item] a, '
                    'a[class*="jobLink"], a[href*="/partner/jobListing"]',
                    timeout=8000
                )
            except Exception:
                pass

            raw_jobs = await page.evaluate("""() => {
                const seen = new Set();
                const results = [];

                const selectors = [
                    'a[data-test="job-title"]',
                    'a[class*="jobLink"]',
                    'a[class*="JobTitle"]',
                    'li[data-id] a[href*="glassdoor"]',
                    'a[href*="/partner/jobListing"]',
                    'a[href*="glassdoor.com/job-listing"]',
                ];

                let anchors = [];
                for (const sel of selectors) {
                    const found = document.querySelectorAll(sel);
                    if (found.length > 0) {
                        anchors = Array.from(found);
                        break;
                    }
                }

                if (anchors.length === 0) {
                    anchors = Array.from(document.querySelectorAll('a[href*="glassdoor.com"]')).filter(a => {
                        const h = a.href.toLowerCase();
                        return h.includes('/job-listing/') || h.includes('/partner/jobListing');
                    });
                }

                for (const a of anchors) {
                    const href = (a.href || '').split('?')[0];
                    if (!href || seen.has(href) || !href.includes('glassdoor.com')) continue;
                    const title = (a.innerText || '').trim();
                    if (!title || title.length < 5) continue;
                    seen.add(href);

                    let card = a;
                    for (let i = 0; i < 8; i++) {
                        if (!card.parentElement) break;
                        card = card.parentElement;
                        if (card.querySelectorAll('a').length >= 2) break;
                    }
                    const cardText = (card.innerText || '').substring(0, 600);

                    const payMatch = cardText.match(/\\$[\\d,]+(?:\\.\\d+)?(?:\\s*[-–]\\s*\\$[\\d,]+(?:\\.\\d+)?)?\\s*\\/?(hr|hour|hourly|yr|year|annually)?/i);
                    const locMatch = cardText.match(/([A-Z][a-z]+(?:[\\s-][A-Za-z]+)*),\\s*[A-Z]{2}/);

                    let company = '';
                    const compEl = card.querySelector('[data-test="employer-name"], [class*="employer" i], [class*="companyName" i]');
                    if (compEl) company = (compEl.innerText || '').trim();

                    results.push({
                        href,
                        title,
                        company,
                        pay_info: payMatch ? payMatch[0] : '',
                        location: locMatch ? locMatch[0] : '',
                        card_text: cardText,
                    });
                }
                return results.slice(0, 25);
            }""")

            log.info(f"Glassdoor: {len(raw_jobs)} jobs for '{query}'")

            for rj in raw_jobs:
                job_id = "gd_" + hashlib.md5(rj["href"].encode()).hexdigest()[:12]
                jobs.append({
                    "job_id": job_id,
                    "portal": "glassdoor",
                    "profile": profile,
                    "title": rj["title"].strip(),
                    "company": rj.get("company", "").strip(),
                    "location": rj.get("location", "").strip(),
                    "pay_info": rj.get("pay_info", "").strip(),
                    "description": rj.get("card_text", ""),
                    "job_url": rj["href"],
                    "apply_url": rj["href"],
                    "is_easy_apply": False,
                })

        except Exception as e:
            log.error(f"Glassdoor search error for '{query}': {e}")
            await safe_screenshot(page, "glassdoor_search_error")
        finally:
            await page.close()
        return jobs
