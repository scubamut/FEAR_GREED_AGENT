"""Configuration loader for the Fear & Greed alert agent."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from .env and environment variables."""

    gemini_api_key: str | None
    gemini_model: str
    fear_threshold: float
    greed_threshold: float
    alert_mode: str
    extreme_drift_realert: float
    smtp_host: str
    smtp_port: int
    smtp_user: str | None
    smtp_password: str | None
    email_from: str | None
    email_to: list[str]
    state_file: Path
    log_dir: Path

    @property
    def email_configured(self) -> bool:
        return bool(
            self.smtp_host
            and self.smtp_port
            and self.smtp_user
            and self.smtp_password
            and self.email_from
            and self.email_to
        )


def _get_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be a number, got {raw!r}") from exc


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got {raw!r}") from exc


def load_settings(env_path: Path | None = None) -> Settings:
    """Load configuration from .env (without overriding existing OS env vars)."""
    target_env = env_path or (PROJECT_ROOT / ".env")
    if target_env.exists():
        load_dotenv(dotenv_path=target_env, override=False)

    alert_mode = os.getenv("ALERT_MODE", "on_enter").strip().lower()
    valid_modes = {"on_enter", "always_when_extreme", "daily_summary"}
    if alert_mode not in valid_modes:
        raise ValueError(
            f"ALERT_MODE must be one of {sorted(valid_modes)}, got {alert_mode!r}"
        )

    raw_recipients = os.getenv("EMAIL_TO", "")
    recipients = [addr.strip() for addr in raw_recipients.split(",") if addr.strip()]

    smtp_user = os.getenv("SMTP_USER") or None
    email_from = os.getenv("EMAIL_FROM") or smtp_user

    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or None,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        fear_threshold=_get_float("FEAR_THRESHOLD", 25.0),
        greed_threshold=_get_float("GREED_THRESHOLD", 75.0),
        alert_mode=alert_mode,
        extreme_drift_realert=_get_float("EXTREME_DRIFT_REALERT", 5.0),
        smtp_host=os.getenv("SMTP_HOST", "smtp.gmail.com").strip(),
        smtp_port=_get_int("SMTP_PORT", 587),
        smtp_user=smtp_user,
        smtp_password=os.getenv("SMTP_PASSWORD") or None,
        email_from=email_from,
        email_to=recipients,
        state_file=PROJECT_ROOT / "state" / "last_state.json",
        log_dir=PROJECT_ROOT / "logs",
    )
