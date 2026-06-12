"""Dice.com applicator — handles the 2-step wizard apply flow."""
import asyncio
import logging
from pathlib import Path

from ..browser import human_delay, safe_screenshot, apply_stealth
from .base import BaseApplicator

log = logging.getLogger(__name__)

DICE_BASE = "https://www.dice.com"


class DiceApplicator(BaseApplicator):

    async def apply(self, job: dict, resume_path: Path) -> tuple[bool, str]:
        page = await self.context.new_page()
        try:
            await apply_stealth(page)
            job_url = job.get("job_url", "")
            if not job_url:
                return False, "No job URL"

            await page.goto(job_url, wait_until="domcontentloaded")

            try:
                await page.wait_for_selector(
                    'a[href*="/job-applications/"]',
                    timeout=10000,
                )
            except Exception:
                pass

            await human_delay(1, 2)

            apply_link = await page.query_selector('a[href*="/job-applications/"]')

            if not apply_link:
                apply_link = await page.query_selector('a:has-text("Apply")')

            if not apply_link:
                raw_id = job_url.rstrip("/").split("/")[-1]
                wizard_url = f"{DICE_BASE}/job-applications/{raw_id}/wizard"
                log.info(f"Dice: no apply link found, navigating direct to wizard: {wizard_url}")
                await page.goto(wizard_url, wait_until="domcontentloaded")
            else:
                href = await apply_link.get_attribute("href")
                if "/wizard" not in href:
                    href = href.rstrip("/") + "/wizard"
                wizard_url = href if href.startswith("http") else DICE_BASE + href
                log.info(f"Dice: navigating to wizard: {wizard_url}")
                await page.goto(wizard_url, wait_until="domcontentloaded")

            await human_delay(2, 3)

            step1_ok = await self._click_button(page, ["Next", "Continue"])
            if not step1_ok:
                await safe_screenshot(page, "dice_step1_fail")
                return False, "Could not advance past Step 1"

            await human_delay(2, 3)

            body = await page.evaluate("() => document.body.innerText")
            if "step 2" not in body.lower() and "review" not in body.lower() and "submit" not in body.lower():
                await safe_screenshot(page, "dice_step2_unexpected")
                log.warning(f"Dice: unexpected content at step 2 for {job.get('title')}")

            submit_ok = await self._click_button(page, ["Submit", "Submit Application"])
            if not submit_ok:
                await safe_screenshot(page, "dice_submit_fail")
                return False, "Could not click Submit on Step 2"

            await human_delay(2, 4)

            final_url = page.url
            final_body = (await page.evaluate("() => document.body.innerText")).lower()

            success_phrases = [
                "application submitted", "successfully applied",
                "thank you for applying", "you have applied",
                "application received", "applied!", "your application",
            ]
            if any(p in final_body for p in success_phrases):
                log.info(f"Dice: ✓ applied to {job.get('title')}")
                return True, "Applied via Dice wizard"

            if "/wizard" not in final_url and DICE_BASE in final_url:
                log.info(f"Dice: ✓ wizard completed (redirected to {final_url})")
                return True, "Applied via Dice wizard"

            await safe_screenshot(page, "dice_success_check_fail")
            return False, f"Submit clicked but success not confirmed (URL={final_url})"

        except Exception as e:
            log.error(f"Dice apply error for {job.get('title')}: {e}")
            await safe_screenshot(page, f"dice_apply_error")
            return False, str(e)
        finally:
            await page.close()

    async def _click_button(self, page, labels: list) -> bool:
        for label in labels:
            for selector in [
                f'button:has-text("{label}")',
                f'input[type="submit"][value="{label}"]',
                f'button[type="submit"]',
            ]:
                try:
                    btn = page.locator(selector).first
                    if await btn.count() > 0 and await btn.is_visible() and await btn.is_enabled():
                        await btn.click()
                        await human_delay(1, 2)
                        return True
                except Exception:
                    pass
        return False
