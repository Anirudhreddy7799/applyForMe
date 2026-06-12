"""
CareerBuilder scraper — major US job board with contract job filtering.
Uses emp=jtco (contractor) filter at search URL level.
"""
import hashlib
import logging
from typing import List, Dict
from urllib.parse import quote_plus

from ..browser import human_delay, safe_screenshot, scroll_page
from .base import BaseScraper

log = logging.getLogger(__name__)

CB_BASE = "https://www.careerbuilder.com"


class CareerBuilderScraper(BaseScraper):

    def __init__(self, context, cfg):
        super().__init__(context, cfg)
        self.portal_name = "careerbuilder"

    async def _is_captcha_page(self, page) -> bool:
        try:
            content = (await page.content()).lower()
            return "verification required" in content or "slide right to secure" in content or "arkose" in content
        except Exception:
            return False

    async def login(self) -> bool:
        page = await self.context.new_page()
        try:
            await page.goto(CB_BASE, wait_until="domcontentloaded")
            await human_delay(2, 3)
            if await self._is_captcha_page(page):
                log.warning(
                    "CareerBuilder: IP-level bot protection (Arkose Labs CAPTCHA) detected. "
                    "CareerBuilder is blocked from this IP — skipping portal."
                )
                return False
            log.info("CareerBuilder: accessible")
            return True
        except Exception as e:
            log.error(f"CareerBuilder login error: {e}")
            return False
        finally:
            await page.close()

    async def search_jobs(self, query: str, profile: str) -> List[Dict]:
        page = await self.context.new_page()
        jobs = []
        try:
            encoded = quote_plus(query)
            # emp=jtco = contractor/freelance; radius=30 miles
            url = f"{CB_BASE}/jobs?keywords={encoded}&emp=jtco&radius=30&pay=65%2B"
            await page.goto(url, wait_until="domcontentloaded")
            await human_delay(2, 4)
            await scroll_page(page)

            try:
                await page.wait_for_selector(
                    'a[class*="job-title"], [data-cb-position] a, a[href*="careerbuilder.com/job/"]',
                    timeout=10000
                )
            except Exception:
                pass

            raw_jobs = await page.evaluate("""() => {
                const seen = new Set();
                const results = [];

                // CareerBuilder job title selectors
                const selectors = [
                    'a[class*="job-title"]',
                    'a[class*="JobTitle"]',
                    'h2.job-title a',
                    'div.data-results-content-child a[href*="careerbuilder.com/job"]',
                    'a[href*="/job/"]',
                    'a[data-cb-position] .show-job-title',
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
                    anchors = Array.from(document.querySelectorAll('a[href*="/job/"]')).filter(
                        a => a.href.includes('careerbuilder.com')
                    );
                }

                for (const a of anchors) {
                    const href = (a.href || '').split('?')[0];
                    if (!href || seen.has(href) || !href.includes('careerbuilder.com')) continue;
                    const title = (a.innerText || a.textContent || '').trim();
                    if (!title || title.length < 5) continue;
                    seen.add(href);

                    let card = a;
                    for (let i = 0; i < 8; i++) {
                        if (!card.parentElement) break;
                        card = card.parentElement;
                        if (card.querySelectorAll('a').length >= 2) break;
                    }
                    const cardText = (card.innerText || '').substring(0, 600);

                    const payMatch = cardText.match(/\\$[\\d,]+(?:\\.\\d+)?(?:\\s*[-–]\\s*\\$[\\d,]+(?:\\.\\d+)?)?\\s*\\/?(hr|hour|hourly|yr|year)?/i);
                    const locMatch = cardText.match(/([A-Z][a-z]+(?:[\\s-][A-Za-z]+)*),\\s*[A-Z]{2}/);

                    let company = '';
                    const compEl = card.querySelector('[class*="comp-title" i], [class*="company" i], [data-cb-position="company"]');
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

            log.info(f"CareerBuilder: {len(raw_jobs)} jobs for '{query}'")

            for rj in raw_jobs:
                job_id = "cb_" + hashlib.md5(rj["href"].encode()).hexdigest()[:12]
                jobs.append({
                    "job_id": job_id,
                    "portal": "careerbuilder",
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
            log.error(f"CareerBuilder search error for '{query}': {e}")
            await safe_screenshot(page, "careerbuilder_search_error")
        finally:
            await page.close()
        return jobs
