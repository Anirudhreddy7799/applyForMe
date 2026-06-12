"""CareerBuilder applicator — handles CB's native apply flow."""
import logging
from pathlib import Path

from ..browser import human_delay, safe_screenshot
from .base import BaseApplicator

log = logging.getLogger(__name__)

CB_BASE = "https://www.careerbuilder.com"


class CareerBuilderApplicator(BaseApplicator):

    async def apply(self, job: dict, resume_path: Path) -> tuple[bool, str]:
        page = await self.context.new_page()
        try:
            await page.goto(job["job_url"], wait_until="domcontentloaded")
            await human_delay(2, 3)

            apply_btn = await page.query_selector(
                'button[id*="apply" i], '
                'a[id*="apply" i], '
                'button:has-text("Apply Now"), '
                'a:has-text("Apply Now"), '
                'button:has-text("Easy Apply"), '
                'button:has-text("Quick Apply"), '
                'button[class*="apply" i]'
            )
            if not apply_btn:
                return False, "No apply button found"

            href = await apply_btn.get_attribute("href") or ""
            if href.startswith("http") and "careerbuilder.com" not in href:
                return False, "External application — skipped"

            await apply_btn.click()
            await human_delay(2, 4)

            return await self._handle_flow(page, resume_path, job)

        except Exception as e:
            log.error(f"CareerBuilder apply error: {e}")
            await safe_screenshot(page, f"cb_apply_error_{job['job_id']}")
            return False, str(e)
        finally:
            await page.close()

    async def _handle_flow(self, page, resume_path: Path, job: dict) -> tuple[bool, str]:
        max_steps = 7
        step = 0
        while step < max_steps:
            step += 1
            await human_delay(1, 2)

            if CB_BASE not in page.url and step > 1:
                return False, f"Redirected to external site: {page.url}"

            if await self._is_success(page):
                return True, "CareerBuilder application submitted"

            file_input = await page.query_selector('input[type="file"]')
            if file_input:
                await file_input.set_input_files(str(resume_path))
                await human_delay(1.5, 2.5)

            await self._fill_fields(page, job)
            advanced = await self._click_next(page)
            if not advanced:
                await safe_screenshot(page, f"cb_stuck_step{step}")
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

        try:
            ta = await page.query_selector("textarea")
            if ta and await ta.is_visible():
                current = await ta.input_value()
                if not current:
                    await ta.fill(self.cfg.get("cover_letter_template", ""))
        except Exception:
            pass

        # Work authorization radio buttons
        await self._answer_work_auth(page)

    async def _answer_work_auth(self, page):
        p = self.cfg["personal"]
        try:
            labels = await page.query_selector_all("label")
            for label in labels:
                text = (await label.inner_text()).lower()
                for_attr = await label.get_attribute("for") or ""
                if "authorized" in text or "eligible to work" in text or "legally" in text:
                    answer = "yes" if p.get("authorized_to_work", True) else "no"
                    if for_attr and answer in for_attr.lower():
                        radio = await page.query_selector(f'input[id="{for_attr}"]')
                        if radio:
                            await radio.click()
                elif "sponsor" in text:
                    answer = "yes" if p.get("require_sponsorship", False) else "no"
                    if for_attr and answer in for_attr.lower():
                        radio = await page.query_selector(f'input[id="{for_attr}"]')
                        if radio:
                            await radio.click()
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
                "application received", "your application was sent",
            ])
        except Exception:
            return False
