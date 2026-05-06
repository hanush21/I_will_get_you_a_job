"""
AI Job Agent — main entrypoint.
Run: python app.py
"""
from __future__ import annotations

import asyncio
import sys
from typing import Any

from loguru import logger
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from config.settings import get_settings
from core.agent import Agent
from core.llm import LLMClient
from core.memory import Memory
from cv.loader import CVLoader
from cv.normalizer import CVNormalizer
from cv.parser import OCRParser
from browser.driver import HumanBrowser
from jobs.apply import ApplicationExecutor
from jobs.matcher import JobMatcher
from jobs.scraper import JobScraper
from storage.database import Database

console = Console()

# ── Windows asyncio fix ────────────────────────────────────────────────────────
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())


def _configure_logging(logs_dir: str) -> None:
    import os
    os.makedirs(logs_dir, exist_ok=True)
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
    )
    logger.add(
        f"{logs_dir}/job_agent_{{time:YYYY-MM-DD}}.log",
        level="DEBUG",
        rotation="1 day",
        retention="7 days",
        encoding="utf-8",
    )


def _banner() -> None:
    console.print(
        Panel(
            "[bold cyan]AI Job Agent[/bold cyan]\n"
            "[dim]Autonomous job search & application system[/dim]",
            border_style="cyan",
        )
    )


def _ask_preferences(settings) -> dict:
    console.print("\n[bold]Session preferences[/bold]")
    target_role = Prompt.ask(
        "Target role",
        default="Software Engineer",
    )
    salary = Prompt.ask(
        "Salary expectation (leave blank to skip)",
        default="",
    )
    location = Prompt.ask(
        "Preferred location",
        default=settings.search.location,
    )
    keywords_default = ", ".join(settings.search.keywords)
    keywords_raw = Prompt.ask(
        "Search keywords (comma-separated)",
        default=keywords_default,
    )
    keywords = [k.strip() for k in keywords_raw.split(",") if k.strip()]
    auto_submit = Confirm.ask("Auto-submit applications?", default=settings.agent.auto_submit)

    return {
        "target_role": target_role,
        "salary": salary,
        "location": location,
        "keywords": keywords,
        "auto_submit": auto_submit,
    }


def _show_stats(stats: dict, cv_name: str) -> None:
    table = Table(title="Session Stats", border_style="cyan")
    table.add_column("Metric", style="bold")
    table.add_column("Value", justify="right")
    table.add_row("CV", cv_name)
    table.add_row("Jobs found", str(stats.get("found", 0)))
    table.add_row("Applied", str(stats.get("applied", 0)))
    table.add_row("Skipped", str(stats.get("skipped", 0)))
    table.add_row("Errors", str(stats.get("errors", 0)))
    console.print(table)


async def run() -> None:
    _banner()

    cfg = get_settings()
    cfg.ensure_dirs()

    # Validate config
    errors = cfg.validate()
    if errors:
        for e in errors:
            console.print(f"[red]Config error:[/red] {e}")
        console.print("[yellow]Copy .env.example to .env and fill in your keys.[/yellow]")
        sys.exit(1)

    _configure_logging(cfg.paths.logs_dir)
    logger.info("AI Job Agent starting …")

    # ── Initialise components ─────────────────────────────────────────────────
    db = Database(cfg.paths.db_path)
    await db.init()
    memory = Memory(db)

    llm = LLMClient(cfg.llm)
    ocr = OCRParser(cfg.agent.ocr_api_key)
    agent = Agent(llm, memory, cfg.agent)

    # ── Process CVs ───────────────────────────────────────────────────────────
    cv_loader = CVLoader(cfg.paths.cvs_dir)
    cv_files = cv_loader.scan()
    if not cv_files:
        console.print(
            f"[red]No PDF CVs found in {cfg.paths.cvs_dir}[/red]\n"
            "Add your CV(s) as PDF files to that folder and restart."
        )
        sys.exit(1)

    normalizer = CVNormalizer(llm, ocr, memory)
    cvs = await normalizer.process_all(cv_files)
    if not cvs:
        console.print("[red]Failed to process any CV. Check OCR API key and PDF files.[/red]")
        sys.exit(1)

    # Use first CV (extend later to multi-CV targeting)
    cv = cvs[0]
    cv_hash = cv_files[0].hash
    console.print(f"[green]Active CV:[/green] {cv.get('name', '?')} ({cv_files[0].filename})")

    # ── User preferences ──────────────────────────────────────────────────────
    preferences = _ask_preferences(cfg)

    # ── Browser + platforms ───────────────────────────────────────────────────
    browser = HumanBrowser(cfg.browser, cfg.rate_limit)
    await browser.launch()

    scraper = JobScraper(browser, agent, memory)
    matcher = JobMatcher(agent, memory)
    executor = ApplicationExecutor(scraper, agent, memory)

    active_platforms = [
        p for p in cfg.search.platforms if p in ("linkedin", "indeed", "infojobs")
    ]
    if not active_platforms:
        console.print("[red]No valid platforms configured.[/red]")
        await browser.close()
        sys.exit(1)

    # Login to all platforms before starting
    await scraper.ensure_logged_in(active_platforms)

    session_id = await db.start_session()
    stats: dict[str, int] = {"found": 0, "applied": 0, "skipped": 0, "errors": 0}

    console.print(
        f"\n[bold green]Starting autonomous application loop[/bold green]\n"
        f"Platforms: {', '.join(active_platforms)}\n"
        f"Keywords: {', '.join(preferences['keywords'])}\n"
        f"Press Ctrl+C to stop.\n"
    )

    try:
        loop_count = 0
        while True:
            loop_count += 1
            logger.info(f"=== Loop {loop_count} ===")

            for platform in active_platforms:
                # Rate-limit check
                applied_last_hour = await memory.applied_count_last_hour(platform)
                if applied_last_hour >= cfg.rate_limit.max_apps_per_hour:
                    logger.info(
                        f"{platform}: rate limit reached "
                        f"({applied_last_hour}/{cfg.rate_limit.max_apps_per_hour}/hr) — sleeping"
                    )
                    continue

                for keyword in preferences["keywords"]:
                    jobs = await scraper.search(platform, keyword, preferences["location"])
                    stats["found"] += len(jobs)

                    for job in jobs:
                        # Re-check rate limit inside loop
                        if await memory.applied_count_last_hour(platform) >= cfg.rate_limit.max_apps_per_hour:
                            logger.info(f"{platform}: hourly limit hit mid-loop")
                            break

                        # Enrich with description
                        try:
                            description = await scraper.get_description(job)
                        except asyncio.CancelledError:
                            raise  # let Ctrl+C propagate cleanly
                        except Exception as exc:
                            logger.warning(f"Could not fetch description for {job.get('title')}: {exc}")
                            description = ""
                        job["description"] = description

                        # LLM match decision
                        match = await matcher.evaluate(job, cv, preferences)
                        if match.decision != "APPLY":
                            stats["skipped"] += 1
                            # Still mark as seen to avoid re-evaluating
                            await memory.mark_applied(
                                job["id"], platform,
                                job.get("title", ""), job.get("company", ""),
                                job.get("url", ""), "skipped", match.reason,
                            )
                            continue

                        # Apply
                        status = await executor.apply(job, cv, cv_hash, preferences)
                        if status == "applied":
                            stats["applied"] += 1
                            console.print(
                                f"[bold green]✓ Applied[/bold green] "
                                f"{job.get('title')} @ {job.get('company')} [{platform}]"
                            )
                        elif status == "error":
                            stats["errors"] += 1
                        else:
                            stats["skipped"] += 1

                        await browser.random_delay()

            _show_stats(stats, cv_files[0].filename)

            # Wait before next loop
            wait = 60 * 5  # 5 minutes between full sweeps
            logger.info(f"Loop complete. Waiting {wait}s before next sweep …")
            await asyncio.sleep(wait)

    except (KeyboardInterrupt, asyncio.CancelledError):
        console.print("\n[yellow]Stopped by user.[/yellow]")
    finally:
        try:
            await db.end_session(session_id, stats)
        except Exception:
            pass
        _show_stats(stats, cv_files[0].filename)
        await browser.close()
        logger.info("AI Job Agent stopped.")


if __name__ == "__main__":
    asyncio.run(run())
