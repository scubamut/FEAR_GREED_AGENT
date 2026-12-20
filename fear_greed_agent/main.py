"""CLI entry point for the 7-indicator Fear & Greed alert agent."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fear_greed_agent.analyzer import analyze_report
from fear_greed_agent.config import Settings, load_settings
from fear_greed_agent.indicators import fetch_fear_greed_report
from fear_greed_agent.notifier import (
    build_email_subject,
    build_plain_text_body,
    send_alert_email,
)
from fear_greed_agent.plotter import generate_plots
from fear_greed_agent.state import AgentState, evaluate_alert, load_state, save_state


def _configure_logging(log_dir: Path, quiet: bool = False) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "agent.log"

    handlers: list[logging.Handler] = [
        logging.FileHandler(log_file, encoding="utf-8"),
    ]
    if not quiet:
        handlers.append(logging.StreamHandler(sys.stdout))

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=handlers,
        force=True,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check the 7 US Stock Market Fear & Greed indicators and send email alerts."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch live indicators and run analysis without sending email or updating state.",
    )
    parser.add_argument(
        "--force-email",
        action="store_true",
        help="Send an alert email regardless of current zone or prior alert state.",
    )
    parser.add_argument(
        "--no-ai",
        action="store_true",
        help="Skip the Gemini API call and use the deterministic summary.",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Print structured JSON output to stdout.",
    )
    parser.add_argument(
        "--plot",
        action="store_true",
        help="Generate interactive HTML and SVG plots for the composite index and all 7 indicators.",
    )
    parser.add_argument(
        "--months",
        type=int,
        default=12,
        help="Months of historical data to include when using --plot (default: 12).",
    )
    parser.add_argument(
        "--plot-dir",
        type=Path,
        default=None,
        help="Output directory for --plot files (default: ./plots).",
    )
    parser.add_argument(
        "--open-plot",
        action="store_true",
        help="Open the generated interactive HTML dashboard in your default browser.",
    )
    return parser.parse_args(argv)


def run(args: argparse.Namespace, settings: Settings | None = None) -> int:
    cfg = settings or load_settings()
    _configure_logging(cfg.log_dir, quiet=args.as_json)
    logger = logging.getLogger(__name__)

    if args.plot:
        logger.info("Generating %d-month plots for the 7 Fear & Greed indicators...", args.months)
        artifacts = generate_plots(
            months=args.months,
            output_dir=args.plot_dir,
            fear_threshold=cfg.fear_threshold,
            greed_threshold=cfg.greed_threshold,
            open_browser=args.open_plot,
        )
        logger.info(
            "Saved plots (%s to %s, %d trading days): %s and %s",
            artifacts.start_date,
            artifacts.end_date,
            artifacts.trading_days,
            artifacts.html_path,
            artifacts.svg_path,
        )
        if not args.force_email and not args.dry_run and not args.as_json:
            print(f"Interactive HTML: {artifacts.html_path}")
            print(f"Vector SVG:       {artifacts.svg_path}")
            return 0

    logger.info("Fetching 7 US stock market Fear & Greed indicators...")
    report = fetch_fear_greed_report(
        fear_threshold=cfg.fear_threshold,
        greed_threshold=cfg.greed_threshold,
    )
    effective_score = (
        report.cnn_headline_score
        if report.cnn_headline_score is not None
        else report.compiled_score
    )

    prev_state = load_state(cfg.state_file)
    decision = evaluate_alert(report, prev_state, cfg, force_email=args.force_email)

    # Always generate analysis during dry-run or whenever an alert will fire
    should_analyze = decision.should_alert or args.dry_run or args.as_json
    analysis = (
        analyze_report(report, decision.reason, cfg, use_ai=not args.no_ai)
        if should_analyze
        else None
    )

    email_sent = False
    if decision.should_alert:
        assert analysis is not None
        if args.dry_run:
            logger.info("[DRY RUN] Alert WOULD send: %s", decision.reason)
        else:
            logger.info("Alert triggered: %s", decision.reason)
            send_alert_email(report, analysis, decision.reason, cfg)
            email_sent = True
            logger.info("Alert email sent to %s.", ", ".join(cfg.email_to))
    else:
        logger.info("No alert triggered: %s", decision.reason)

    if not args.dry_run:
        new_state = AgentState(
            last_checked_at=report.fetched_at,
            last_score=effective_score,
            last_zone=report.zone,
            last_alerted_at=report.fetched_at if email_sent else prev_state.last_alerted_at,
            last_alerted_score=effective_score if email_sent else prev_state.last_alerted_score,
            last_alerted_zone=report.zone if email_sent else prev_state.last_alerted_zone,
        )
        save_state(cfg.state_file, new_state)

    if args.as_json:
        output = {
            "report": report.to_dict(),
            "alert_decision": {
                "should_alert": decision.should_alert,
                "reason": decision.reason,
                "email_sent": email_sent,
                "dry_run": args.dry_run,
            },
            "analysis": {
                "text": analysis.text,
                "used_gemini": analysis.used_gemini,
                "model": analysis.model,
                "error": analysis.error,
            }
            if analysis
            else None,
        }
        print(json.dumps(output, indent=2))
    else:
        print("\n" + "=" * 72)
        print(build_email_subject(report))
        print("=" * 72)
        if analysis is not None:
            print(build_plain_text_body(report, analysis, decision.reason))
        else:
            for idx, ind in enumerate(report.indicators, start=1):
                print(f"  {idx}. {ind.name}: {ind.score:.1f}/100 [{ind.rating}]")
            print(f"\nDecision: {decision.reason}")
        print("=" * 72)

    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        return run(args)
    except Exception as exc:  # noqa: BLE001
        logging.exception("Fear & Greed agent failed: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
