from __future__ import annotations

import hashlib
import json
from pathlib import Path

import aiosqlite


_SCHEMA = """
CREATE TABLE IF NOT EXISTS cv_cache (
    cv_hash     TEXT PRIMARY KEY,
    filename    TEXT NOT NULL,
    raw_text    TEXT,
    structured  TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS qa_cache (
    q_hash      TEXT PRIMARY KEY,
    question    TEXT NOT NULL,
    answer      TEXT NOT NULL,
    platform    TEXT,
    context     TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS applied_jobs (
    job_id      TEXT NOT NULL,
    platform    TEXT NOT NULL,
    title       TEXT,
    company     TEXT,
    url         TEXT,
    status      TEXT DEFAULT 'applied',
    llm_reason  TEXT,
    applied_at  TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (job_id, platform)
);

CREATE TABLE IF NOT EXISTS cover_letters (
    cache_key   TEXT PRIMARY KEY,
    content     TEXT NOT NULL,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sessions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at   TEXT DEFAULT (datetime('now')),
    ended_at     TEXT,
    jobs_found   INTEGER DEFAULT 0,
    jobs_applied INTEGER DEFAULT 0,
    jobs_skipped INTEGER DEFAULT 0,
    errors       INTEGER DEFAULT 0
);
"""


class Database:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    async def init(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.executescript(_SCHEMA)
            await db.commit()

    # ── CV cache ──────────────────────────────────────────────────────────────

    async def get_cv(self, cv_hash: str) -> dict | None:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM cv_cache WHERE cv_hash = ?", (cv_hash,)
            ) as cur:
                row = await cur.fetchone()
        if not row:
            return None
        data = dict(row)
        data["structured"] = json.loads(data["structured"]) if data["structured"] else None
        return data

    async def save_cv(
        self, cv_hash: str, filename: str, raw_text: str, structured: dict
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO cv_cache (cv_hash, filename, raw_text, structured)"
                " VALUES (?, ?, ?, ?)",
                (cv_hash, filename, raw_text, json.dumps(structured, ensure_ascii=False)),
            )
            await db.commit()

    # ── Q&A cache ─────────────────────────────────────────────────────────────

    @staticmethod
    def _q_hash(question: str) -> str:
        return hashlib.md5(question.lower().strip().encode()).hexdigest()

    async def get_answer(self, question: str) -> str | None:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT answer FROM qa_cache WHERE q_hash = ?", (self._q_hash(question),)
            ) as cur:
                row = await cur.fetchone()
        return row[0] if row else None

    async def save_answer(
        self, question: str, answer: str, platform: str = None, context: str = None
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO qa_cache (q_hash, question, answer, platform, context)"
                " VALUES (?, ?, ?, ?, ?)",
                (self._q_hash(question), question, answer, platform, context),
            )
            await db.commit()

    # ── Applied jobs ──────────────────────────────────────────────────────────

    async def is_applied(self, job_id: str, platform: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT 1 FROM applied_jobs WHERE job_id = ? AND platform = ?",
                (job_id, platform),
            ) as cur:
                return await cur.fetchone() is not None

    async def save_applied_job(
        self,
        job_id: str,
        platform: str,
        title: str,
        company: str,
        url: str,
        status: str = "applied",
        llm_reason: str = None,
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO applied_jobs"
                " (job_id, platform, title, company, url, status, llm_reason)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (job_id, platform, title, company, url, status, llm_reason),
            )
            await db.commit()

    async def applied_count_last_hour(self, platform: str = None) -> int:
        # Only count genuine applications, not skips
        query = (
            "SELECT COUNT(*) FROM applied_jobs"
            " WHERE status = 'applied' AND applied_at > datetime('now', '-1 hour')"
        )
        params: tuple = ()
        if platform:
            query += " AND platform = ?"
            params = (platform,)
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(query, params) as cur:
                row = await cur.fetchone()
        return row[0] if row else 0

    async def get_applied_jobs(self, limit: int = 100) -> list[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM applied_jobs ORDER BY applied_at DESC LIMIT ?", (limit,)
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in rows]

    # ── Cover letters ─────────────────────────────────────────────────────────

    async def get_cover_letter(self, cache_key: str) -> str | None:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT content FROM cover_letters WHERE cache_key = ?", (cache_key,)
            ) as cur:
                row = await cur.fetchone()
        return row[0] if row else None

    async def save_cover_letter(self, cache_key: str, content: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO cover_letters (cache_key, content) VALUES (?, ?)",
                (cache_key, content),
            )
            await db.commit()

    # ── Sessions ──────────────────────────────────────────────────────────────

    async def start_session(self) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute("INSERT INTO sessions DEFAULT VALUES")
            await db.commit()
            return cur.lastrowid

    async def end_session(self, session_id: int, stats: dict) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE sessions SET ended_at = datetime('now'), jobs_found = ?,"
                " jobs_applied = ?, jobs_skipped = ?, errors = ? WHERE id = ?",
                (
                    stats.get("found", 0),
                    stats.get("applied", 0),
                    stats.get("skipped", 0),
                    stats.get("errors", 0),
                    session_id,
                ),
            )
            await db.commit()
