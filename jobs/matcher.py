from __future__ import annotations

from loguru import logger

from core.agent import Agent, MatchResult
from core.memory import Memory


class JobMatcher:
    def __init__(self, agent: Agent, memory: Memory) -> None:
        self.agent = agent
        self.memory = memory

    async def evaluate(
        self, job: dict, cv: dict, preferences: dict
    ) -> MatchResult:
        platform = job.get("platform", "")
        job_id = job.get("id", "")

        # Skip already applied
        if await self.memory.is_applied(job_id, platform):
            logger.debug(f"Already applied: {job.get('title')} @ {job.get('company')}")
            return MatchResult("SKIP", 1.0, "Already applied", 0)

        result = await self.agent.should_apply(cv, job, preferences)
        logger.info(
            f"[{result.decision}] {job.get('title')} @ {job.get('company')}"
            f" | score={result.match_score} conf={result.confidence:.2f}"
            f" | {result.reason}"
        )
        return result
