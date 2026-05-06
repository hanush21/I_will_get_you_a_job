from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


# ── helpers ──────────────────────────────────────────────────────────────────

def _bool(key: str, default: bool = False) -> bool:
    return os.getenv(key, str(default)).lower() in ("true", "1", "yes")


def _float(key: str, default: float) -> float:
    try:
        return float(os.getenv(key, str(default)))
    except ValueError:
        return default


def _int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, str(default)))
    except ValueError:
        return default


def _list(key: str, default: str = "") -> list[str]:
    raw = os.getenv(key, default)
    return [s.strip() for s in raw.split(",") if s.strip()]


# ── sub-settings ─────────────────────────────────────────────────────────────

@dataclass
class LLMSettings:
    provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "deepseek"))
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    deepseek_api_key: str = field(default_factory=lambda: os.getenv("DEEPSEEK_API_KEY", ""))
    deepseek_base_url: str = field(default_factory=lambda: os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
    deepseek_model: str = field(default_factory=lambda: os.getenv("DEEPSEEK_MODEL", "deepseek-chat"))

    @property
    def api_key(self) -> str:
        return self.deepseek_api_key if self.provider == "deepseek" else self.openai_api_key

    @property
    def model(self) -> str:
        return self.deepseek_model if self.provider == "deepseek" else self.openai_model

    @property
    def base_url(self) -> str | None:
        return self.deepseek_base_url if self.provider == "deepseek" else None


@dataclass
class BrowserSettings:
    headless: bool = field(default_factory=lambda: _bool("HEADLESS", False))
    # channel: chrome | msedge | chromium (default = bundled Playwright Chromium)
    channel: str = field(default_factory=lambda: os.getenv("BROWSER_CHANNEL", "chromium"))
    # If true, use the user's real installed browser profile (already logged in everywhere)
    use_system_browser: bool = field(default_factory=lambda: _bool("USE_SYSTEM_BROWSER", False))
    # Custom profile path — auto-detected from channel if left empty
    data_dir: str = field(default_factory=lambda: os.getenv("BROWSER_DATA_DIR", ""))
    page_load_timeout: int = field(default_factory=lambda: _int("PAGE_LOAD_TIMEOUT", 30000))

    def resolved_data_dir(self) -> str:
        """Return the profile directory to use."""
        if self.data_dir:
            return self.data_dir
        if self.use_system_browser:
            return _default_profile_dir(self.channel)
        return "./browser_data"


def _default_profile_dir(channel: str) -> str:
    """Auto-detect Windows profile directory for a given browser channel."""
    import platform
    local_app = Path(os.environ.get("LOCALAPPDATA", ""))
    roaming = Path(os.environ.get("APPDATA", ""))

    if platform.system() != "Windows":
        # Linux/Mac fallbacks
        home = Path.home()
        if "edge" in channel:
            return str(home / ".config" / "microsoft-edge" / "Default")
        return str(home / ".config" / "google-chrome" / "Default")

    if "edge" in channel:
        return str(local_app / "Microsoft" / "Edge" / "User Data")
    if "chrome" in channel:
        return str(local_app / "Google" / "Chrome" / "User Data")
    # Bundled Chromium — use isolated dir
    return "./browser_data"


@dataclass
class SearchSettings:
    keywords: list[str] = field(default_factory=lambda: _list("JOB_KEYWORDS", "Software Engineer"))
    location: str = field(default_factory=lambda: os.getenv("JOB_LOCATION", "Remote"))
    country: str = field(default_factory=lambda: os.getenv("JOB_COUNTRY", "US"))
    platforms: list[str] = field(default_factory=lambda: _list("PLATFORMS", "linkedin,indeed"))


@dataclass
class RateLimitSettings:
    max_apps_per_hour: int = field(default_factory=lambda: _int("MAX_APPS_PER_HOUR", 10))
    delay_min: float = field(default_factory=lambda: _float("DELAY_MIN", 2.0))
    delay_max: float = field(default_factory=lambda: _float("DELAY_MAX", 6.0))


@dataclass
class AgentSettings:
    confidence_threshold: float = field(default_factory=lambda: _float("CONFIDENCE_THRESHOLD", 0.75))
    auto_submit: bool = field(default_factory=lambda: _bool("AUTO_SUBMIT", True))
    ocr_api_key: str = field(default_factory=lambda: os.getenv("OCR_SPACE_API_KEY", "helloworld"))


@dataclass
class PathSettings:
    db_path: str = field(default_factory=lambda: os.getenv("DB_PATH", "./data/job_agent.db"))
    logs_dir: str = field(default_factory=lambda: os.getenv("LOGS_DIR", "./logs"))
    cvs_dir: str = field(default_factory=lambda: os.getenv("CVS_DIR", "./CVs"))


# ── root settings ─────────────────────────────────────────────────────────────

@dataclass
class Settings:
    llm: LLMSettings = field(default_factory=LLMSettings)
    browser: BrowserSettings = field(default_factory=BrowserSettings)
    search: SearchSettings = field(default_factory=SearchSettings)
    rate_limit: RateLimitSettings = field(default_factory=RateLimitSettings)
    agent: AgentSettings = field(default_factory=AgentSettings)
    paths: PathSettings = field(default_factory=PathSettings)

    def ensure_dirs(self) -> None:
        for p in [
            Path(self.paths.db_path).parent,
            Path(self.paths.logs_dir),
            Path(self.paths.cvs_dir),
            Path(self.browser.data_dir),
        ]:
            p.mkdir(parents=True, exist_ok=True)

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.llm.api_key:
            errors.append(f"Missing API key for provider '{self.llm.provider}'")
        if not self.agent.ocr_api_key:
            errors.append("OCR_SPACE_API_KEY not set")
        if not self.search.keywords:
            errors.append("JOB_KEYWORDS not set")
        return errors


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
