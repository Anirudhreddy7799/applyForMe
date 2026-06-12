"""ZipRecruiter applicator — 1-Click Apply flow."""
import logging
from pathlib import Path

from ..browser import human_delay, safe_screenshot
from .base import BaseApplicator

log = logging.getLogger(__name__)


class ZipRecruiterApplicator(BaseApplicator):

    async def apply(self, job: dict, resume_path: Path) -> tuple[bool, str]:
        page = await self.context.new_page()
        try:
            await page.goto(job["job_url"], wait_until="domcontentloaded")
            await human_delay(2, 3)

            # ZipRecruiter 1-Click Apply button
            apply_btn = await page.query_selector(
                'button[data-testid="apply-button"], '
                'a[data-testid="apply-button"], '
                'button.apply_button, '
                'button:has-text("Quick Apply"), '
                'button:has-text("1-Click Apply"), '
                'a:has-text("Apply Now")'
            )
            if not apply_btn:
                return False, "No apply button found"

            btn_text = (await apply_btn.inner_text()).lower()
            if "company" in btn_text or "external" in btn_text:
                return False, "External application — skipped"

            await apply_btn.click()
            await human_delay(2, 4)

            return await self._handle_flow(page, resume_path)

        except Exception as e:
            log.error(f"ZipRecruiter apply error: {e}")
            await safe_screenshot(page, f"zip_apply_error_{job['job_id']}")
            return False, str(e)
        finally:
            await page.close()

    async def _handle_flow(self, page, resume_path: Path) -> tuple[bool, str]:
        max_steps = 6
        step = 0
        while step < max_steps:
            step += 1
            await human_delay(1, 2)

            if await self._is_success(page):
                return True, "ZipRecruiter application submitted"

            # File upload
            file_input = await page.query_selector('input[type="file"]')
            if file_input:
                await file_input.set_input_files(str(resume_path))
                await human_delay(1.5, 2.5)

            await self._fill_fields(page)
            advanced = await self._click_next(page)
            if not advanced:
                await safe_screenshot(page, f"zip_stuck_step{step}")
                return False, f"Stuck at step {step}"

        return False, "Exceeded max steps"

    async def _fill_fields(self, page, job: dict = None):
        p = self.cfg["personal"]
        loc = self._get_location(job or {})
        fields = {
            'input[name*="first_name"], input[placeholder*="First"]': p.get("first_name", ""),
            'input[name*="last_name"], input[placeholder*="Last"]': p.get("last_name", ""),
            'input[type="email"]': p.get("email", ""),
            'input[type="tel"]': p.get("phone", ""),
            'input[name*="city"], input[placeholder*="City"]': loc["city"],
            'input[name*="state"]': loc["state"],
            'input[name*="zip"], input[placeholder*="Zip"]': loc["zip"],
        }
        for sel, val in fields.items():
            if not val:
                continue
            try:
                el = await page.query_selector(sel)
                if el and await el.is_visible():
                    if not await el.input_value():
                        await el.fill(val)
            except Exception:
                pass

    async def _click_next(self, page) -> bool:
        for sel in [
            'button[type="submit"]',
            'button:has-text("Submit Application")',
            'button:has-text("Apply")',
            'button:has-text("Next")',
            'button:has-text("Continue")',
        ]:
            try:
                btn = await page.query_selector(sel)
                if btn and await btn.is_visible() and await btn.is_enabled():
                    await btn.click()
                    await human_delay(1, 2.5)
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
                "application received"
            ])
        except Exception:
            return False
