"""Glassdoor applicator — handles Easy Apply and standard application flows."""
import logging
from pathlib import Path

from ..browser import human_delay, safe_screenshot
from .base import BaseApplicator

log = logging.getLogger(__name__)

GD_BASE = "https://www.glassdoor.com"


class GlassdoorApplicator(BaseApplicator):

    async def apply(self, job: dict, resume_path: Path) -> tuple[bool, str]:
        page = await self.context.new_page()
        try:
            await page.goto(job["job_url"], wait_until="domcontentloaded")
            await human_delay(2, 3)

            # Dismiss any modal overlays first
            try:
                dismiss = await page.query_selector(
                    'button[alt="Close"], button[aria-label="Close"], '
                    '.modal_closeIcon, button[class*="close" i]'
                )
                if dismiss and await dismiss.is_visible():
                    await dismiss.click()
                    await human_delay(0.5, 1)
            except Exception:
                pass

            # Find apply button
            apply_btn = await page.query_selector(
                'button[data-test="apply-button"], '
                'a[data-test="apply-button"], '
                'button:has-text("Easy Apply"), '
                'button:has-text("Apply Now"), '
                'a:has-text("Apply Now"), '
                'button[class*="apply" i]'
            )
            if not apply_btn:
                return False, "No apply button found"

            btn_text = (await apply_btn.inner_text()).lower()
            href = await apply_btn.get_attribute("href") or ""

            # Skip if redirect off Glassdoor
            if href.startswith("http") and "glassdoor.com" not in href:
                return False, "External application — skipped"

            await apply_btn.click()
            await human_delay(2, 4)

            # Check if opened a new tab
            pages = self.context.pages
            if len(pages) > 1:
                page = pages[-1]

            # Check if redirected to external site
            if "glassdoor.com" not in page.url:
                return False, f"Redirected to external site: {page.url}"

            return await self._handle_flow(page, resume_path, job)

        except Exception as e:
            log.error(f"Glassdoor apply error: {e}")
            await safe_screenshot(page, f"glassdoor_apply_error_{job['job_id']}")
            return False, str(e)
        finally:
            await page.close()

    async def _handle_flow(self, page, resume_path: Path, job: dict) -> tuple[bool, str]:
        max_steps = 7
        step = 0
        while step < max_steps:
            step += 1
            await human_delay(1, 2)

            if await self._is_success(page):
                return True, "Glassdoor application submitted"

            file_input = await page.query_selector('input[type="file"]')
            if file_input:
                await file_input.set_input_files(str(resume_path))
                await human_delay(1.5, 2.5)

            await self._fill_fields(page, job)
            advanced = await self._click_next(page)
            if not advanced:
                await safe_screenshot(page, f"glassdoor_stuck_step{step}")
                return False, f"Stuck at step {step}"

        return False, "Exceeded max steps"

    async def _fill_fields(self, page, job: dict = None):
        p = self.cfg["personal"]
        ans = self.cfg.get("answers", {})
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

        # Years experience
        try:
            exp_el = await page.query_selector('input[name*="year" i], input[placeholder*="year" i]')
            if exp_el and await exp_el.is_visible():
                if not await exp_el.input_value():
                    await exp_el.fill(str(ans.get("years_experience", "10")))
        except Exception:
            pass

        # Cover letter textarea
        try:
            ta = await page.query_selector("textarea")
            if ta and await ta.is_visible():
                current = await ta.input_value()
                if not current:
                    await ta.fill(self.cfg.get("cover_letter_template", ""))
        except Exception:
            pass

        # Work auth radio buttons
        await self._handle_work_auth(page)

    async def _handle_work_auth(self, page):
        p = self.cfg["personal"]
        try:
            radios = await page.query_selector_all('input[type="radio"]')
            for radio in radios:
                label = await radio.get_attribute("aria-label") or ""
                value = (await radio.get_attribute("value") or "").lower()
                label_lower = label.lower()
                if "authorized" in label_lower or "legally" in label_lower or "eligible" in label_lower:
                    if p.get("authorized_to_work", True) and ("yes" in label_lower or "yes" in value):
                        await radio.click()
                    elif not p.get("authorized_to_work", True) and ("no" in label_lower or "no" in value):
                        await radio.click()
                elif "sponsor" in label_lower:
                    needs = p.get("require_sponsorship", False)
                    if needs and ("yes" in label_lower or "yes" in value):
                        await radio.click()
                    elif not needs and ("no" in label_lower or "no" in value):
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
                "application received", "your application has been",
            ])
        except Exception:
            return False
