from __future__ import annotations

from loguru import logger

from browser.indeed import IndeedAutomator
from browser.infojobs import InfoJobsAutomator
from browser.linkedin import LinkedInAutomator
from core.agent import Agent
from core.memory import Memory
from jobs.scraper import JobScraper


class ApplicationExecutor:
    def __init__(self, scraper: JobScraper, agent: Agent, memory: Memory) -> None:
        self.scraper = scraper
        self.agent = agent
        self.memory = memory

    async def apply(
        self,
        job: dict,
        cv: dict,
        cv_hash: str,
        preferences: dict,
    ) -> str:
        """Execute the application flow. Returns 'applied' | 'skipped' | 'error'."""
        platform = job.get("platform", "")
        automator = self.scraper.get_automator(platform)

        # Always re-navigate to the clean job URL so the Easy Apply button is fresh.
        # LinkedIn adds tracking params after get_description; those pages may not
        # show the button in the same position.
        if job.get("url"):
            await self.scraper.browser.goto(job["url"])

        try:
            status = await automator.apply(job, cv, preferences, cv_hash)
        except Exception as exc:
            logger.error(f"Apply error for {job.get('title')}: {exc}")
            status = "error"

        # Persist result
        await self.memory.mark_applied(
            job_id=job["id"],
            platform=platform,
            title=job.get("title", ""),
            company=job.get("company", ""),
            url=job.get("url", ""),
            status=status,
        )
        return status
