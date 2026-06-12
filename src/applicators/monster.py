"""Monster.com applicator — handles Monster's native apply and Easy Apply flows."""
import logging
from pathlib import Path

from ..browser import human_delay, safe_screenshot
from .base import BaseApplicator

log = logging.getLogger(__name__)

MONSTER_BASE = "https://www.monster.com"


class MonsterApplicator(BaseApplicator):

    async def apply(self, job: dict, resume_path: Path) -> tuple[bool, str]:
        page = await self.context.new_page()
        try:
            await page.goto(job["job_url"], wait_until="domcontentloaded")
            await human_delay(2, 3)

            # Find apply button (Monster has "Apply Now" or "Easy Apply")
            apply_btn = await page.query_selector(
                'button[data-testid="apply-button"], '
                'a[data-testid="apply-button"], '
                'button:has-text("Apply Now"), '
                'a:has-text("Apply Now"), '
                'button:has-text("Easy Apply"), '
                'button:has-text("Quick Apply"), '
                'a[class*="apply" i]'
            )
            if not apply_btn:
                return False, "No apply button found"

            btn_text = (await apply_btn.inner_text()).lower()
            href = await apply_btn.get_attribute("href") or ""

            # Skip if redirects to external company site
            if "monster.com" not in href and href.startswith("http"):
                return False, "External application — skipped"

            await apply_btn.click()
            await human_delay(2, 4)

            # Monster may open apply in same tab or a modal
            return await self._handle_flow(page, resume_path, job)

        except Exception as e:
            log.error(f"Monster apply error: {e}")
            await safe_screenshot(page, f"monster_apply_error_{job['job_id']}")
            return False, str(e)
        finally:
            await page.close()

    async def _handle_flow(self, page, resume_path: Path, job: dict) -> tuple[bool, str]:
        max_steps = 7
        step = 0
        while step < max_steps:
            step += 1
            await human_delay(1, 2)

            # Check if redirected off Monster (external company site)
            if MONSTER_BASE not in page.url and step > 1:
                return False, f"Redirected to external site: {page.url}"

            if await self._is_success(page):
                return True, "Monster application submitted"

            # File upload
            file_input = await page.query_selector('input[type="file"]')
            if file_input:
                await file_input.set_input_files(str(resume_path))
                await human_delay(1.5, 2.5)

            await self._fill_fields(page, job)
            advanced = await self._click_next(page)
            if not advanced:
                await safe_screenshot(page, f"monster_stuck_step{step}")
                return False, f"Stuck at step {step}"

        return False, "Exceeded max steps"

    async def _fill_fields(self, page, job: dict = None):
        p = self.cfg["personal"]
        loc = self._get_location(job or {})

        field_map = {
            'input[name*="firstName" i], input[placeholder*="First" i]': p.get("first_name", ""),
            'input[name*="lastName" i], input[placeholder*="Last" i]': p.get("last_name", ""),
            'input[type="email"], input[name*="email" i]': p.get("email", ""),
            'input[type="tel"], input[name*="phone" i]': p.get("phone", ""),
            'input[name*="city" i], input[placeholder*="City" i]': loc["city"],
            'input[name*="state" i]': loc["state"],
            'input[name*="zip" i], input[placeholder*="Zip" i]': loc["zip"],
        }
        for sel, val in field_map.items():
            if not val:
                continue
            try:
                el = await page.query_selector(sel)
                if el and await el.is_visible():
                    if not await el.input_value():
                        await el.fill(val)
            except Exception:
                pass

        # Cover letter / message textarea
        try:
            ta = await page.query_selector("textarea")
            if ta and await ta.is_visible():
                current = await ta.input_value()
                if not current:
                    await ta.fill(self.cfg.get("cover_letter_template", ""))
        except Exception:
            pass

    async def _click_next(self, page) -> bool:
        for sel in [
            'button[type="submit"]',
            'button:has-text("Submit Application")',
            'button:has-text("Submit")',
            'button:has-text("Apply")',
            'button:has-text("Next")',
            'button:has-text("Continue")',
            'input[type="submit"]',
        ]:
            try:
                btn = await page.query_selector(sel)
                if btn and await btn.is_visible() and await btn.is_enabled():
                    await btn.click()
                    await human_delay(1.5, 2.5)
                    return True
            except Exception:
                pass
        return False

    async def _is_success(self, page) -> bool:
        try:
            content = (await page.content()).lower()
            return any(kw in content for kw in [
                "application submitted", "thank you for applying",
                "successfully applied", "you have applied",
                "application received", "your application has been sent",
            ])
        except Exception:
            return False
