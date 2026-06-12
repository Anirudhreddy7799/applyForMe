"""Base scraper interface."""
from abc import ABC, abstractmethod
from typing import List, Dict
from playwright.async_api import BrowserContext


class BaseScraper(ABC):

    def __init__(self, context: BrowserContext, cfg: dict):
        self.context = context
        self.cfg = cfg
        self.portal_name: str = ""

    @abstractmethod
    async def login(self) -> bool:
        """Log in to the portal. Returns True on success."""
        ...

    @abstractmethod
    async def search_jobs(self, query: str, profile: str) -> List[Dict]:
        """
        Search for jobs matching the query.
        Returns list of job dicts with at minimum:
          job_id, title, company, location, pay_info, description, job_url, portal
        """
        ...
