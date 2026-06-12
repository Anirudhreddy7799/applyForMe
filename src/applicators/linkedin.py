"""LinkedIn Easy Apply applicator — handles multi-step modal."""
import asyncio
import logging
from pathlib import Path

from ..browser import human_delay, safe_screenshot, human_type
from .base import BaseApplicator

log = logging.getLogger(__name__)

LI_BASE = "https://www.linkedin.com"


class LinkedInApplicator(BaseApplicator):

    async def apply(self, job: dict, resume_path: Path) -> tuple[bool, str]:
        page = await self.context.new_page()
        try:
            await page.goto(job["job_url"], wait_until="domcontentloaded")
            await human_delay(2, 3)

            # Click Easy Apply button
            easy_apply_btn = await page.query_selector(
                'button.jobs-apply-button, '
                'button[aria-label*="Easy Apply"], '
                'button:has-text("Easy Apply")'
            )
            if not easy_apply_btn:
                return False, "No Easy Apply button — external application"

            await easy_apply_btn.click()
            await human_delay(1.5, 2.5)

            # Handle modal steps
            return await self._handle_modal(page, resume_path, job)

        except Exception as e:
            log.error(f"LinkedIn apply error: {e}")
            await safe_screenshot(page, f"li_apply_error_{job['job_id']}")
            return False, str(e)
        finally:
            await page.close()

    async def _handle_modal(self, page, resume_path: Path, job: dict = None) -> tuple[bool, str]:
        max_steps = 10
        step = 0
        while step < max_steps:
            step += 1
            await human_delay(1, 2)

            # Success check
            if await self._is_success(page):
                return True, "LinkedIn Easy Apply submitted"

            # Error state
            error_el = await page.query_selector(".artdeco-inline-feedback--error")
            if error_el:
                err_text = await error_el.inner_text()
                log.warning(f"LinkedIn form error: {err_text}")

            # Resume upload
            file_input = await page.query_selector('input[type="file"]')
            if file_input:
                await file_input.set_input_files(str(resume_path))
                await human_delay(1.5, 2.5)

            # Fill form fields
            await self._fill_step(page, job)

            # Click Next / Review / Submit
            submitted = await self._advance(page)
            if not submitted:
                await safe_screenshot(page, f"li_stuck_step{step}")
                return False, f"Stuck at step {step}"

        return False, "Exceeded max modal steps"

    async def _fill_step(self, page, job: dict = None):
        """Fill visible fields on the current modal step."""
        p = self.cfg["personal"]
        ans = self.cfg.get("answers", {})
        loc = self._get_location(job or {})

        # Phone number
        phone_el = await page.query_selector(
            'input[id*="phoneNumber"], input[aria-label*="Phone"]'
        )
        if phone_el and await phone_el.is_visible():
            val = await phone_el.input_value()
            if not val:
                await phone_el.fill(p.get("phone", ""))

        # City / location — dynamic based on job
        city_el = await page.query_selector('input[id*="city"], input[aria-label*="City"]')
        if city_el and await city_el.is_visible():
            val = await city_el.input_value()
            if not val:
                await city_el.fill(loc["display"])

        # Years of experience inputs
        exp_inputs = await page.query_selector_all('input[id*="years"], input[aria-label*="years"]')
        for inp in exp_inputs:
            if await inp.is_visible():
                val = await inp.input_value()
                if not val:
                    await inp.fill(str(ans.get("years_experience", "5")))

        # Generic text inputs that are empty
        all_inputs = await page.query_selector_all('input[type="text"]:visible')
        for inp in all_inputs[:5]:  # don't overfill
            try:
                if await inp.is_visible():
                    val = await inp.input_value()
                    label = await inp.get_attribute("aria-label") or ""
                    placeholder = await inp.get_attribute("placeholder") or ""
                    combined = (label + placeholder).lower()
                    if not val:
                        if "first" in combined:
                            await inp.fill(p.get("first_name", ""))
                        elif "last" in combined:
                            await inp.fill(p.get("last_name", ""))
                        elif "email" in combined:
                            await inp.fill(p.get("email", ""))
                        elif "linkedin" in combined:
                            await inp.fill(p.get("linkedin_url", ""))
            except Exception:
                pass

        # Select dropdowns
        selects = await page.query_selector_all("select:visible")
        for sel in selects[:5]:
            try:
                options = await sel.query_selector_all("option")
                if len(options) > 1:
                    # Select first non-empty option if nothing selected
                    val = await sel.input_value()
                    if not val and len(options) > 1:
                        opt_val = await options[1].get_attribute("value")
                        if opt_val:
                            await sel.select_option(opt_val)
            except Exception:
                pass

        # Sponsorship / authorization radio buttons
        await self._handle_radio_questions(page)

    async def _handle_radio_questions(self, page):
        """Answer common Yes/No questions on LinkedIn forms."""
        p = self.cfg["personal"]
        # Authorized to work
        try:
            radios = await page.query_selector_all('input[type="radio"]')
            for radio in radios:
                label = await radio.get_attribute("aria-label") or ""
                label_lower = label.lower()
                if "authorized" in label_lower or "legally" in label_lower:
                    if p.get("authorized_to_work", True) and "yes" in label_lower:
                        await radio.click()
                    elif not p.get("authorized_to_work", True) and "no" in label_lower:
                        await radio.click()
                elif "sponsor" in label_lower:
                    needs = p.get("require_sponsorship", False)
                    if needs and "yes" in label_lower:
                        await radio.click()
                    elif not needs and "no" in label_lower:
                        await radio.click()
        except Exception:
            pass

    async def _advance(self, page) -> bool:
        """Click Next, Review, or Submit."""
        for selector, label in [
            ('button[aria-label="Submit application"]', "Submit"),
            ('button[aria-label="Review your application"]', "Review"),
            ('button:has-text("Submit application")', "Submit"),
            ('button:has-text("Review")', "Review"),
            ('button:has-text("Next")', "Next"),
            ('button:has-text("Continue")', "Continue"),
        ]:
            try:
                btn = await page.query_selector(selector)
                if btn and await btn.is_visible() and await btn.is_enabled():
                    await btn.click()
                    await human_delay(1.5, 2.5)
                    return True
            except Exception:
                pass

        # Dismiss error modals
        try:
            dismiss = await page.query_selector('button[aria-label="Dismiss"]')
            if dismiss:
                await dismiss.click()
        except Exception:
            pass
        return False

    async def _is_success(self, page) -> bool:
        try:
            content = (await page.content()).lower()
            return any(kw in content for kw in [
                "application submitted", "applied", "your application was sent",
                "thank you for applying", "application was submitted"
            ])
        except Exception:
            return False
