"""High-level semantic cache built on top of the Database."""
from __future__ import annotations

import hashlib
import json

from storage.database import Database


class Memory:
    def __init__(self, db: Database) -> None:
        self.db = db

    # ── CV ────────────────────────────────────────────────────────────────────

    async def get_cv(self, cv_hash: str) -> dict | None:
        row = await self.db.get_cv(cv_hash)
        return row["structured"] if row else None

    async def save_cv(
        self, cv_hash: str, filename: str, raw_text: str, structured: dict
    ) -> None:
        await self.db.save_cv(cv_hash, filename, raw_text, structured)

    # ── Q&A ───────────────────────────────────────────────────────────────────

    async def get_answer(self, question: str) -> str | None:
        return await self.db.get_answer(question)

    async def save_answer(
        self,
        question: str,
        answer: str,
        platform: str = None,
        context: str = None,
    ) -> None:
        await self.db.save_answer(question, answer, platform, context)

    # ── Applied jobs ──────────────────────────────────────────────────────────

    async def is_applied(self, job_id: str, platform: str) -> bool:
        return await self.db.is_applied(job_id, platform)

    async def mark_applied(
        self,
        job_id: str,
        platform: str,
        title: str,
        company: str,
        url: str,
        status: str = "applied",
        llm_reason: str = None,
    ) -> None:
        await self.db.save_applied_job(job_id, platform, title, company, url, status, llm_reason)

    async def applied_count_last_hour(self, platform: str = None) -> int:
        return await self.db.applied_count_last_hour(platform)

    # ── Cover letters ─────────────────────────────────────────────────────────

    def _cover_key(self, cv_hash: str, job_id: str) -> str:
        return hashlib.md5(f"{cv_hash}:{job_id}".encode()).hexdigest()

    async def get_cover_letter(self, cv_hash: str, job_id: str) -> str | None:
        return await self.db.get_cover_letter(self._cover_key(cv_hash, job_id))

    async def save_cover_letter(self, cv_hash: str, job_id: str, content: str) -> None:
        await self.db.save_cover_letter(self._cover_key(cv_hash, job_id), content)
