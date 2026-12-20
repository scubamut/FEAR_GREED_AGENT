"""Alert decision logic and persistent state tracking."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from fear_greed_agent.config import Settings
from fear_greed_agent.indicators import FearGreedReport

EXTREME_ZONES = {"extreme_fear", "extreme_greed"}


@dataclass
class AgentState:
    """Last recorded run and alert status."""

    last_checked_at: str | None = None
    last_score: float | None = None
    last_zone: str | None = None
    last_alerted_at: str | None = None
    last_alerted_score: float | None = None
    last_alerted_zone: str | None = None


@dataclass(frozen=True)
class AlertDecision:
    """Whether an alert should fire and why."""

    should_alert: bool
    reason: str


def load_state(path: Path) -> AgentState:
    if not path.exists():
        return AgentState()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return AgentState(
            last_checked_at=raw.get("last_checked_at"),
            last_score=raw.get("last_score"),
            last_zone=raw.get("last_zone"),
            last_alerted_at=raw.get("last_alerted_at"),
            last_alerted_score=raw.get("last_alerted_score"),
            last_alerted_zone=raw.get("last_alerted_zone"),
        )
    except (OSError, json.JSONDecodeError):
        return AgentState()


def save_state(path: Path, state: AgentState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(asdict(state), indent=2), encoding="utf-8")
    tmp_path.replace(path)


def evaluate_alert(
    report: FearGreedReport,
    prev_state: AgentState,
    settings: Settings,
    force_email: bool = False,
) -> AlertDecision:
    """Decide whether to send an email alert for the current Fear & Greed report."""
    score = report.cnn_headline_score if report.cnn_headline_score is not None else report.compiled_score
    zone = report.zone

    if force_email:
        return AlertDecision(True, f"Forced email run (score {score:.1f} - {report.rating}).")

    if settings.alert_mode == "daily_summary":
        return AlertDecision(True, f"Daily summary mode enabled (score {score:.1f} - {report.rating}).")

    if zone not in EXTREME_ZONES:
        return AlertDecision(
            False,
            (
                f"Score {score:.1f} ({report.rating}) is between thresholds "
                f"({settings.fear_threshold:.0f} and {settings.greed_threshold:.0f}); no alert needed."
            ),
        )

    if settings.alert_mode == "always_when_extreme":
        return AlertDecision(
            True,
            f"Score {score:.1f} is in {report.rating} (always_when_extreme mode).",
        )

    # Default mode: on_enter
    if prev_state.last_zone != zone:
        prev_label = prev_state.last_zone or "no prior state"
        return AlertDecision(
            True,
            f"Entered {report.rating} (score {score:.1f}; previous zone: {prev_label}).",
        )

    # Already in the same extreme zone: optionally re-alert on deeper extreme move
    drift = settings.extreme_drift_realert
    if drift > 0 and prev_state.last_alerted_score is not None:
        if zone == "extreme_fear" and (prev_state.last_alerted_score - score) >= drift:
            return AlertDecision(
                True,
                (
                    f"Extreme Fear deepened by {prev_state.last_alerted_score - score:.1f} pts "
                    f"({prev_state.last_alerted_score:.1f} -> {score:.1f})."
                ),
            )
        if zone == "extreme_greed" and (score - prev_state.last_alerted_score) >= drift:
            return AlertDecision(
                True,
                (
                    f"Extreme Greed intensified by {score - prev_state.last_alerted_score:.1f} pts "
                    f"({prev_state.last_alerted_score:.1f} -> {score:.1f})."
                ),
            )

    return AlertDecision(
        False,
        (
            f"Already alerted for {report.rating} "
            f"(current {score:.1f}, last alerted {prev_state.last_alerted_score}); skipping duplicate alert."
        ),
    )
