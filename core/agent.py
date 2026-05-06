from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any

from loguru import logger
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

from config.settings import AgentSettings
from core.llm import LLMClient
from core.memory import Memory
from core.prompts import Prompts

console = Console()


@dataclass
class MatchResult:
    decision: str        # "APPLY" | "SKIP"
    confidence: float
    reason: str
    match_score: int


@dataclass
class QAResult:
    answer: str
    confidence: float
    needs_human: bool


class Agent:
    """Decision-making brain: job matching, Q&A, cover letters."""

    def __init__(
        self, llm: LLMClient, memory: Memory, settings: AgentSettings
    ) -> None:
        self.llm = llm
        self.memory = memory
        self.settings = settings
        self._prompts = Prompts()

    # ── Job matching ──────────────────────────────────────────────────────────

    async def should_apply(
        self,
        cv: dict,
        job: dict,
        preferences: dict,
    ) -> MatchResult:
        user_prompt = Prompts.MATCH_USER.format(
            cv_json=json.dumps(cv, ensure_ascii=False, indent=2),
            target_role=preferences.get("target_role", ""),
            salary=preferences.get("salary", "open"),
            location=preferences.get("location", "Remote"),
            job_title=job.get("title", ""),
            job_company=job.get("company", ""),
            job_location=job.get("location", ""),
            job_description=job.get("description", "")[:3000],
        )
        try:
            data = await self.llm.complete_json(Prompts.MATCH_SYSTEM, user_prompt)
            return MatchResult(
                decision=data.get("decision", "SKIP"),
                confidence=float(data.get("confidence", 0)),
                reason=data.get("reason", ""),
                match_score=int(data.get("match_score", 0)),
            )
        except Exception as exc:
            logger.error(f"Match LLM error: {exc}")
            return MatchResult("SKIP", 0.0, str(exc), 0)

    # ── Q&A ───────────────────────────────────────────────────────────────────

    async def answer_question(
        self,
        question: str,
        cv: dict,
        job: dict,
        answer_type: str = "text",
        options: list[str] | None = None,
        platform: str = None,
    ) -> QAResult:
        cached = await self.memory.get_answer(question)
        if cached:
            logger.debug(f"Q&A cache hit: {question[:60]}")
            return QAResult(answer=cached, confidence=1.0, needs_human=False)

        user_prompt = Prompts.QA_USER.format(
            cv_json=json.dumps(cv, ensure_ascii=False, indent=2),
            job_title=job.get("title", ""),
            job_company=job.get("company", ""),
            question=question,
            answer_type=answer_type,
            options=", ".join(options) if options else "N/A",
        )
        try:
            data = await self.llm.complete_json(Prompts.QA_SYSTEM, user_prompt)
            result = QAResult(
                answer=str(data.get("answer", "")),
                confidence=float(data.get("confidence", 0)),
                needs_human=bool(data.get("needs_human", False)),
            )
        except Exception as exc:
            logger.error(f"QA LLM error: {exc}")
            result = QAResult("", 0.0, True)

        if result.confidence < self.settings.confidence_threshold or result.needs_human:
            result = await self._human_qa(question, options, result)

        if result.answer:
            await self.memory.save_answer(question, result.answer, platform)

        return result

    # ── Cover letter ─────────────────────────────────────────────────────────

    async def generate_cover_letter(
        self, cv: dict, job: dict, cv_hash: str
    ) -> str:
        job_id = job.get("id", job.get("url", ""))
        cached = await self.memory.get_cover_letter(cv_hash, job_id)
        if cached:
            return cached

        user_prompt = Prompts.COVER_USER.format(
            cv_json=json.dumps(cv, ensure_ascii=False, indent=2),
            job_title=job.get("title", ""),
            job_company=job.get("company", ""),
            job_description=job.get("description", "")[:2000],
        )
        letter = await self.llm.complete(
            Prompts.COVER_SYSTEM, user_prompt, temperature=0.7, max_tokens=600
        )
        await self.memory.save_cover_letter(cv_hash, job_id, letter)
        return letter

    # ── Human-in-loop helpers ─────────────────────────────────────────────────

    async def _human_qa(
        self, question: str, options: list[str] | None, llm_result: QAResult
    ) -> QAResult:
        loop = asyncio.get_event_loop()
        console.print(
            Panel(
                f"[yellow]Human input required[/yellow]\n\n"
                f"Question: [bold]{question}[/bold]\n"
                + (f"Options: {', '.join(options)}\n" if options else "")
                + (f"\nLLM suggestion: [dim]{llm_result.answer}[/dim]" if llm_result.answer else ""),
                title="[red]⚠  Manual Input Needed",
                border_style="red",
            )
        )
        answer = await loop.run_in_executor(
            None,
            lambda: Prompt.ask("Your answer (Enter to accept LLM suggestion)"),
        )
        final = answer.strip() or llm_result.answer
        return QAResult(answer=final, confidence=1.0, needs_human=False)

    async def human_checkpoint(self, reason: str) -> None:
        """Pause and wait for user confirmation."""
        loop = asyncio.get_event_loop()
        console.print(
            Panel(
                f"[bold red]{reason}[/bold red]\n\nResolve the issue in the browser, then press Enter.",
                title="[red]⚠  Human Intervention Required",
                border_style="red",
            )
        )
        await loop.run_in_executor(None, input, "")
        console.print("[green]Resuming...[/green]")
