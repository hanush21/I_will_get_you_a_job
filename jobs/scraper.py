from __future__ import annotations

from loguru import logger

from browser.driver import HumanBrowser
from browser.indeed import IndeedAutomator
from browser.infojobs import InfoJobsAutomator
from browser.linkedin import LinkedInAutomator
from core.agent import Agent
from core.memory import Memory


_AUTOMATORS = {
    "linkedin": LinkedInAutomator,
    "indeed": IndeedAutomator,
    "infojobs": InfoJobsAutomator,
}


class JobScraper:
    def __init__(self, browser: HumanBrowser, agent: Agent, memory: Memory) -> None:
        self.browser = browser
        self.agent = agent
        self.memory = memory
        self._automators: dict = {}

    def get_automator(self, platform: str):
        if platform not in self._automators:
            cls = _AUTOMATORS.get(platform)
            if not cls:
                raise ValueError(f"Unknown platform: {platform}")
            self._automators[platform] = cls(self.browser, self.agent, self.memory)
        return self._automators[platform]

    async def ensure_logged_in(self, platforms: list[str]) -> None:
        for platform in platforms:
            automator = self.get_automator(platform)
            try:
                await automator.ensure_logged_in()
            except Exception as exc:
                logger.error(f"{platform} login check failed: {exc}")

    async def search(
        self, platform: str, keywords: str, location: str
    ) -> list[dict]:
        automator = self.get_automator(platform)
        try:
            jobs = await automator.search_jobs(keywords, location)
            logger.info(f"{platform}: found {len(jobs)} jobs for '{keywords}'")
            return jobs
        except Exception as exc:
            logger.error(f"{platform} search failed: {exc}")
            return []

    async def get_description(self, job: dict) -> str:
        platform = job.get("platform", "")
        automator = self.get_automator(platform)
        try:
            return await automator.get_job_description(job)
        except Exception as exc:
            logger.error(f"Failed to get description for {job.get('title')}: {exc}")
            return ""
