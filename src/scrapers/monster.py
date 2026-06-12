"""
Monster.com scraper — general job board with contract filtering.
Monster uses dynamic React rendering; jobs are contract-filtered at search URL.
"""
import hashlib
import logging
from typing import List, Dict
from urllib.parse import quote_plus

from ..browser import human_delay, safe_screenshot, scroll_page
from .base import BaseScraper

log = logging.getLogger(__name__)

MONSTER_BASE = "https://www.monster.com"


class MonsterScraper(BaseScraper):

    def __init__(self, context, cfg):
        super().__init__(context, cfg)
        self.portal_name = "monster"

    async def _is_captcha_page(self, page) -> bool:
        title = (await page.title()).lower()
        content = ""
        try:
            content = (await page.content()).lower()
        except Exception:
            pass
        return (
            "verification required" in title or
            "verification required" in content or
            "slide right to secure" in content or
            "arkose" in content
        )

    async def login(self) -> bool:
        creds = self.cfg["portals"].get("monster", {})
        if not creds.get("username") or not creds.get("password"):
            log.info("Monster: no credentials, checking guest access...")

        page = await self.context.new_page()
        try:
            await page.goto(MONSTER_BASE, wait_until="domcontentloaded")
            await human_delay(2, 3)
            if await self._is_captcha_page(page):
                log.warning(
                    "Monster: IP-level bot protection (Arkose Labs CAPTCHA) detected. "
                    "Monster is blocked from this IP — skipping portal. "
                    "Consider using a residential proxy or disabling monster in config."
                )
                return False
            log.info("Monster: accessible, proceeding as guest")
            return True
        except Exception as e:
            log.error(f"Monster login error: {e}")
            return False
        finally:
            await page.close()

    async def search_jobs(self, query: str, profile: str) -> List[Dict]:
        page = await self.context.new_page()
        jobs = []
        try:
            encoded = quote_plus(query)
            # Contract job type filter: jt=contract
            url = f"{MONSTER_BASE}/jobs/search?q={encoded}&where=&cy=us&jt=contract&radius=20"
            await page.goto(url, wait_until="domcontentloaded")
            await human_delay(2, 4)
            await scroll_page(page)

            # Wait for job cards to render
            try:
                await page.wait_for_selector(
                    '[data-testid="jobTitle"], a[href*="/job-openings/"], a[href*="/jobs/"]',
                    timeout=10000
                )
            except Exception:
                pass

            raw_jobs = await page.evaluate("""() => {
                const seen = new Set();
                const results = [];

                // Monster job title links
                const selectors = [
                    'a[data-testid="jobTitle"]',
                    'a[class*="JobTitle"]',
                    'a[class*="job-title"]',
                    'h2 a[href*="monster.com"]',
                    'h3 a[href*="monster.com"]',
                ];

                let anchors = [];
                for (const sel of selectors) {
                    const found = document.querySelectorAll(sel);
                    if (found.length > 0) {
                        anchors = Array.from(found);
                        break;
                    }
                }

                // Fallback: all anchors with monster job URLs
                if (anchors.length === 0) {
                    anchors = Array.from(document.querySelectorAll('a[href*="/job-openings/"], a[href*="monster.com/jobs/"]'));
                }

                for (const a of anchors) {
                    const href = (a.href || '').split('?')[0];
                    if (!href || seen.has(href) || !href.includes('monster.com')) continue;
                    const title = (a.innerText || '').trim();
                    if (!title || title.length < 5) continue;
                    seen.add(href);

                    // Walk up for card context
                    let card = a;
                    for (let i = 0; i < 7; i++) {
                        if (!card.parentElement) break;
                        card = card.parentElement;
                        if (card.querySelectorAll('a').length >= 2) break;
                    }
                    const cardText = (card.innerText || '').substring(0, 600);

                    const payMatch = cardText.match(/\\$[\\d,]+(?:\\.\\d+)?(?:\\s*[-–]\\s*\\$[\\d,]+(?:\\.\\d+)?)?\\s*\\/?(hr|hour|hourly|yr|year|annually)?/i);
                    const locMatch = cardText.match(/([A-Z][a-z]+(?:[\\s-][A-Za-z]+)*),\\s*[A-Z]{2}/);

                    // Company: look for nearby company element
                    let company = '';
                    const compEl = card.querySelector('[data-testid="company"], [class*="company" i], [class*="employer" i]');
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

            log.info(f"Monster: {len(raw_jobs)} jobs for '{query}'")

            for rj in raw_jobs:
                job_id = "mon_" + hashlib.md5(rj["href"].encode()).hexdigest()[:12]
                jobs.append({
                    "job_id": job_id,
                    "portal": "monster",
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
            log.error(f"Monster search error for '{query}': {e}")
            await safe_screenshot(page, "monster_search_error")
        finally:
            await page.close()
        return jobs
