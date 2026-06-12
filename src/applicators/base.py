"""Base applicator interface."""
from abc import ABC, abstractmethod
from typing import Optional
from pathlib import Path
from playwright.async_api import BrowserContext

from ..location_helper import get_location_for_job


class BaseApplicator(ABC):

    def __init__(self, context: BrowserContext, cfg: dict):
        self.context = context
        self.cfg = cfg

    @abstractmethod
    async def apply(self, job: dict, resume_path: Path) -> tuple[bool, str]:
        """
        Apply to a job.
        Returns (success: bool, notes: str)
        """
        ...

    def _get_answer(self, key: str, default: str = "") -> str:
        return str(self.cfg.get("answers", {}).get(key, default))

    def _personal(self, key: str) -> str:
        return str(self.cfg.get("personal", {}).get(key, ""))

    def _get_location(self, job: dict) -> dict:
        """
        Return location fields dynamically based on the job posting location.
        Falls back to config location if set, otherwise resolves from job.
        """
        cfg_loc = self.cfg.get("personal", {}).get("location", {})
        # If user has explicitly set city/state in config, use it
        if cfg_loc.get("city") and cfg_loc.get("state"):
            return {
                "city": cfg_loc["city"],
                "state": cfg_loc["state"],
                "zip": cfg_loc.get("zip", ""),
                "display": f"{cfg_loc['city']}, {cfg_loc['state']}",
            }
        # Otherwise derive from job location
        return get_location_for_job(job)
