"""Runtime configuration loaded from environment variables and optional .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int) -> int:
    if value is None or value.strip() == "":
        return default
    return int(value.strip())


def _parse_float(value: str | None, default: float) -> float:
    if value is None or value.strip() == "":
        return default
    return float(value.strip())


@dataclass(frozen=True)
class Settings:
    db_path: Path = Path("data/tenders.db")
    output_dir: Path = Path("output")
    headless: bool = True
    timeout_seconds: int = 20
    user_agent: str = (
        "NepalTenderWatcher/1.0 "
        "(+https://github.com/bhargav59/nepal-tender-watcher; respects robots.txt)"
    )
    default_crawl_delay: float = 5.0
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    digest_from: str = ""
    digest_to: str = ""

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.digest_from and self.digest_to)

    @classmethod
    def from_env(cls, env_file: str | Path | None = ".env") -> Settings:
        if env_file and Path(env_file).exists():
            load_dotenv(env_file)
        return cls(
            db_path=Path(os.getenv("TENDER_DB_PATH", "data/tenders.db")),
            output_dir=Path(os.getenv("TENDER_OUTPUT_DIR", "output")),
            headless=_parse_bool(os.getenv("TENDER_HEADLESS"), True),
            timeout_seconds=_parse_int(os.getenv("TENDER_TIMEOUT_SECONDS"), 20),
            user_agent=os.getenv(
                "TENDER_USER_AGENT",
                cls.user_agent,
            ),
            default_crawl_delay=_parse_float(os.getenv("TENDER_DEFAULT_CRAWL_DELAY"), 5.0),
            smtp_host=os.getenv("SMTP_HOST", "").strip(),
            smtp_port=_parse_int(os.getenv("SMTP_PORT"), 587),
            smtp_user=os.getenv("SMTP_USER", "").strip(),
            smtp_password=os.getenv("SMTP_PASSWORD", ""),
            smtp_use_tls=_parse_bool(os.getenv("SMTP_USE_TLS"), True),
            digest_from=os.getenv("DIGEST_FROM", "").strip(),
            digest_to=os.getenv("DIGEST_TO", "").strip(),
        )
