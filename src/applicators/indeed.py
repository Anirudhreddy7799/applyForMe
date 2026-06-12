"""Indeed applicator — handles Indeed's native apply flow."""
import logging
from pathlib import Path

from ..browser import human_delay, safe_screenshot
from .base import BaseApplicator

log = logging.getLogger(__name__)


class IndeedApplicator(BaseApplicator):

    async def apply(self, job: dict, resume_path: Path) -> tuple[bool, str]:
        page = await self.context.new_page()
        try:
            await page.goto(job["job_url"], wait_until="domcontentloaded")
            await human_delay(2, 3)

            # Click apply button
            apply_btn = await page.query_selector(
                'button[id*="indeedApplyButton"], '
                'button:has-text("Apply now"), '
                'a:has-text("Apply on company site")'
            )
            if not apply_btn:
                return False, "No apply button found"

            btn_text = await apply_btn.inner_text()
            if "company site" in btn_text.lower():
                return False, "External application — skipped"

            await apply_btn.click()
            await human_delay(2, 4)

            # Handle Indeed's apply flow (sometimes opens new tab)
            pages = self.context.pages
            if len(pages) > 1:
                page = pages[-1]

            return await self._handle_flow(page, resume_path)

        except Exception as e:
            log.error(f"Indeed apply error: {e}")
            await safe_screenshot(page, f"indeed_apply_error_{job['job_id']}")
            return False, str(e)
        finally:
            await page.close()

    async def _handle_flow(self, page, resume_path: Path) -> tuple[bool, str]:
        max_steps = 8
        step = 0
        while step < max_steps:
            step += 1
            await human_delay(1.5, 3)

            if await self._is_success(page):
                return True, "Indeed application submitted"

            # Resume upload
            file_input = await page.query_selector('input[type="file"]')
            if file_input:
                await file_input.set_input_files(str(resume_path))
                await human_delay(2, 3)

            await self._fill_fields(page)

            advanced = await self._click_next(page)
            if not advanced:
                await safe_screenshot(page, f"indeed_stuck_step{step}")
                return False, f"Stuck at step {step}"

        return False, "Exceeded max steps"

    async def _fill_fields(self, page, job: dict = None):
        p = self.cfg["personal"]
        ans = self.cfg.get("answers", {})
        loc = self._get_location(job or {})

        field_map = {
            'input[name*="firstName"]': p.get("first_name", ""),
            'input[name*="lastName"]': p.get("last_name", ""),
            'input[type="email"]': p.get("email", ""),
            'input[type="tel"]': p.get("phone", ""),
            'input[name*="city"]': loc["city"],
            'input[name*="state"]': loc["state"],
            'input[name*="zip"], input[name*="postal"]': loc["zip"],
        }
        for sel, val in field_map.items():
            if not val:
                continue
            try:
                el = await page.query_selector(sel)
                if el and await el.is_visible():
                    current = await el.input_value()
                    if not current:
                        await el.fill(val)
            except Exception:
                pass

        # Answers to questions
        try:
            textareas = await page.query_selector_all("textarea")
            for ta in textareas:
                if await ta.is_visible():
                    val = await ta.input_value()
                    if not val:
                        await ta.fill(self.cfg.get("cover_letter_template", ""))
        except Exception:
            pass

        # Yes/No radio buttons for work authorization
        await self._answer_yes_no(page)

    async def _answer_yes_no(self, page):
        p = self.cfg["personal"]
        try:
            labels = await page.query_selector_all("label")
            for label in labels:
                text = (await label.inner_text()).lower()
                for_attr = await label.get_attribute("for") or ""

                if "authorized" in text or "eligible to work" in text:
                    answer = "Yes" if p.get("authorized_to_work", True) else "No"
                    radio_sel = f'input[id="{for_attr}"]' if for_attr else None
                    if radio_sel:
                        radio = await page.query_selector(radio_sel)
                        if radio:
                            radio_label = (await radio.get_attribute("value") or "").lower()
                            if answer.lower() in radio_label:
                                await radio.click()
        except Exception:
            pass

    async def _click_next(self, page) -> bool:
        for sel in [
            'button[type="submit"]',
            'button:has-text("Submit")',
            'button:has-text("Apply")',
            'button:has-text("Continue")',
            'button:has-text("Next")',
            'input[type="submit"]',
        ]:
            try:
                btn = await page.query_selector(sel)
                if btn and await btn.is_visible() and await btn.is_enabled():
                    await btn.click()
                    await human_delay(1.5, 3)
                    return True
            except Exception:
                pass
        return False

    async def _is_success(self, page) -> bool:
        try:
            content = (await page.content()).lower()
            return any(kw in content for kw in [
                "application submitted", "application received",
                "thank you for applying", "successfully applied",
                "your application has been", "you applied"
            ])
        except Exception:
            return False
