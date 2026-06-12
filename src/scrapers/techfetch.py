"""
TechFetch.com scraper — the #1 portal for C2C IT contract roles.
Uses stealth + session cookies to scrape job listings.

TechFetch blocks automated form submissions via Cloudflare WAF.
Strategy: scrape the homepage (featured jobs), matched-jobs page,
and category-specific listing pages via simple GET requests.
All jobs on TechFetch are C2C contract by nature.
"""
import hashlib
import logging
from typing import List, Dict

from ..browser import human_delay, safe_screenshot, scroll_page, apply_stealth
from .base import BaseScraper

log = logging.getLogger(__name__)

TF_BASE = "https://www.techfetch.com"

# Category pages per profile — these are GET requests, not blocked by Cloudflare
PROFILE_CATEGORIES = {
    "frontend": [
        f"{TF_BASE}/job-description/react-developer-jobs/",
        f"{TF_BASE}/job-description/angular-developer-jobs/",
        f"{TF_BASE}/job-description/javascript-developer-jobs/",
        f"{TF_BASE}/job-description/ui-developer-jobs/",
        f"{TF_BASE}/",  # homepage always has recent jobs
    ],
    "backend": [
        f"{TF_BASE}/it-jobs/java-j2ee.html",
        f"{TF_BASE}/it-jobs/dot-net-vb-asp-csharp.html",
        f"{TF_BASE}/",
    ],
    "fullstack": [
        f"{TF_BASE}/it-jobs/java-j2ee.html",
        f"{TF_BASE}/",
    ],
}

# Matched jobs for logged-in users
MATCHED_JOBS_URL = f"{TF_BASE}/js/more-resumes-jobs.aspx?matchedjobs=true"


class TechFetchScraper(BaseScraper):

    def __init__(self, context, cfg):
        super().__init__(context, cfg)
        self.portal_name = "techfetch"

    async def login(self) -> bool:
        """
        TechFetch password auth. Finds the correct login page by exploring the nav.
        Falls back to guest mode (jobs are publicly visible).
        """
        creds = self.cfg["portals"].get("techfetch", {})
        page = await self.context.new_page()
        try:
            await apply_stealth(page)
            await page.goto(TF_BASE, wait_until="domcontentloaded")
            await human_delay(2, 3)

            title = await page.title()
            if "403" in title or "blocked" in title.lower():
                log.error("TechFetch: blocked even on homepage")
                return False

            # Check if already logged in (Candidate dashboard links visible)
            dashboard_link = await page.query_selector('a[href*="js_my_resume"], a[href*="Dashboard"]')
            if dashboard_link:
                log.info("TechFetch: already logged in (session active)")
                return True

            # Try to find and navigate to candidate login
            # TechFetch login might be via a link in the nav or a modal
            if creds.get("username") and creds.get("password"):
                login_urls = [
                    f"{TF_BASE}/js/js-quick-registration1.aspx",
                    f"{TF_BASE}/candidate-login.aspx",
                    f"{TF_BASE}/js/js_login.aspx",
                ]
                for login_url in login_urls:
                    await page.goto(login_url, wait_until="domcontentloaded")
                    await human_delay(1, 2)
                    email_el = await page.query_selector('input[type="email"], input[name*="email" i]')
                    if email_el and await email_el.is_visible():
                        await email_el.fill(creds["username"])
                        pw_el = await page.query_selector('input[type="password"]')
                        if pw_el:
                            await pw_el.fill(creds["password"])
                            await pw_el.press("Enter")
                            await human_delay(2, 3)
                            if "js_my_resume" in page.url or "dashboard" in page.url.lower():
                                log.info("TechFetch: login successful")
                                return True
                        break

            log.info("TechFetch: operating as guest — scraping public job listings")
            return True

        except Exception as e:
            log.error(f"TechFetch init error: {e}")
            return True  # guest mode
        finally:
            await page.close()

    async def search_jobs(self, query: str, profile: str) -> List[Dict]:
        """
        Scrape TechFetch using simple GET page loads to avoid Cloudflare WAF blocks.
        Scrapes the homepage featured jobs + category pages for the given profile.
        """
        page = await self.context.new_page()
        jobs = []
        try:
            await apply_stealth(page)

            # Pages to scrape for this profile
            pages_to_scrape = [TF_BASE, MATCHED_JOBS_URL]

            # Add profile-specific category pages
            for cat_url in PROFILE_CATEGORIES.get(profile, [TF_BASE]):
                if cat_url not in pages_to_scrape:
                    pages_to_scrape.append(cat_url)

            seen_hrefs = set()

            for page_url in pages_to_scrape:
                try:
                    await page.goto(page_url, wait_until="domcontentloaded")
                    await human_delay(2, 3)

                    title = await page.title()
                    if "cloudflare" in title.lower() or "blocked" in title.lower() or "attention" in title.lower():
                        log.debug(f"TechFetch: Cloudflare blocked {page_url}")
                        continue

                    await scroll_page(page)

                    # Extract /job-description/ links
                    raw = await page.evaluate("""() => {
                        const seen = new Set();
                        const results = [];
                        const anchors = Array.from(document.querySelectorAll('a[href*="/job-description/"]'));
                        for (const a of anchors) {
                            const href = a.href;
                            if (!href || seen.has(href) || href.includes('Apply') || href.includes('#')) continue;
                            const text = (a.innerText || '').trim();
                            if (!text || text.length < 4 || ['Apply'].includes(text)) continue;
                            seen.add(href);

                            let card = a;
                            for (let i = 0; i < 6; i++) {
                                if (!card.parentElement) break;
                                card = card.parentElement;
                                if (card.querySelectorAll('a').length >= 2) break;
                            }
                            const cardText = (card.innerText || '').substring(0, 500);
                            const locMatch = cardText.match(/([A-Z][a-z]+(?:[\\s-][A-Za-z]+)*),\\s*[A-Z]{2}/);
                            const payMatch = cardText.match(/\\$[\\d,]+(?:\\.\\d+)?(?:\\s*[-–]\\s*\\$[\\d,]+)?\\s*\\/?(hr|hour)?/i);

                            results.push({
                                href,
                                title: text,
                                location: locMatch ? locMatch[0] : '',
                                pay_info: payMatch ? payMatch[0] : '',
                                card_text: cardText,
                            });
                        }
                        return results.slice(0, 30);
                    }""")

                    for rj in raw:
                        if rj["href"] in seen_hrefs:
                            continue
                        seen_hrefs.add(rj["href"])

                        # Skip "Apply" links and non-job links
                        if rj["title"].lower() in ["apply", "view", "more"]:
                            continue

                        job_id = "tf_" + hashlib.md5(rj["href"].encode()).hexdigest()[:12]
                        jobs.append({
                            "job_id": job_id,
                            "portal": "techfetch",
                            "profile": profile,
                            "title": rj["title"].strip(),
                            "company": "",
                            "location": rj.get("location", "").strip(),
                            "pay_info": rj.get("pay_info", "").strip(),
                            "description": rj.get("card_text", ""),
                            "job_url": rj["href"],
                            "apply_url": rj["href"],
                            "is_easy_apply": True,
                        })

                except Exception as e:
                    log.debug(f"TechFetch: error scraping {page_url}: {e}")
                    continue

            log.info(f"TechFetch: {len(jobs)} jobs for '{query}' (profile={profile})")

        except Exception as e:
            log.error(f"TechFetch search error: {e}")
            await safe_screenshot(page, "techfetch_search_error")
        finally:
            await page.close()
        return jobs
