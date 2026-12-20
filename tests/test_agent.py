"""Unit tests for the 7-indicator Fear & Greed agent."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fear_greed_agent.analyzer import AnalysisResult
from fear_greed_agent.config import Settings
from fear_greed_agent.indicators import (
    HISTORICAL_SERIES_MAP,
    INDICATOR_SPECS,
    FearGreedReport,
    HistoricalDataset,
    IndicatorSnapshot,
    classify_score,
    fetch_fear_greed_history,
    fetch_fear_greed_report,
)
from fear_greed_agent.notifier import build_email_subject, build_html_body, build_plain_text_body
from fear_greed_agent.plotter import generate_plots
from fear_greed_agent.state import AgentState, evaluate_alert


def _make_settings(**overrides) -> Settings:
    base = dict(
        gemini_api_key=None,
        gemini_model="gemini-2.5-flash",
        fear_threshold=25.0,
        greed_threshold=75.0,
        alert_mode="on_enter",
        extreme_drift_realert=5.0,
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_user="user@example.com",
        smtp_password="app-password",
        email_from="user@example.com",
        email_to=["user@example.com"],
        state_file=Path("state/last_state.json"),
        log_dir=Path("logs"),
    )
    base.update(overrides)
    return Settings(**base)


def _make_report(score: float) -> FearGreedReport:
    zone, rating = classify_score(score)
    indicators = [
        IndicatorSnapshot(
            key=key,
            name=name,
            description=desc,
            score=score,
            rating=rating,
            raw_value=12.34,
            previous_value=12.0,
            reference_value=11.5 if "vix" in key or "sp500" in key else None,
            timestamp="2026-12-19T14:00:00+00:00",
        )
        for key, name, desc in INDICATOR_SPECS
    ]
    return FearGreedReport(
        fetched_at="2026-12-19T15:00:00+00:00",
        market_timestamp="2026-12-19T14:00:00+00:00",
        compiled_score=score,
        cnn_headline_score=score,
        rating=rating,
        zone=zone,
        previous_close=score + 2.0,
        previous_1_week=50.0,
        previous_1_month=55.0,
        previous_1_year=60.0,
        indicators=indicators,
    )


class TestFearGreedAgent(unittest.TestCase):
    def test_classify_score_boundaries(self) -> None:
        self.assertEqual(classify_score(10.0), ("extreme_fear", "Extreme Fear"))
        self.assertEqual(classify_score(24.9), ("extreme_fear", "Extreme Fear"))
        self.assertEqual(classify_score(25.0), ("fear", "Fear"))
        self.assertEqual(classify_score(50.0), ("neutral", "Neutral"))
        self.assertEqual(classify_score(75.0), ("greed", "Greed"))
        self.assertEqual(classify_score(75.1), ("extreme_greed", "Extreme Greed"))

    def test_alert_triggers_on_entering_extreme_fear(self) -> None:
        settings = _make_settings()
        decision = evaluate_alert(
            _make_report(22.0),
            AgentState(last_zone="fear", last_score=31.0),
            settings,
        )
        self.assertTrue(decision.should_alert)

    def test_no_duplicate_alert_when_staying_extreme_without_drift(self) -> None:
        settings = _make_settings(extreme_drift_realert=5.0)
        decision = evaluate_alert(
            _make_report(20.0),
            AgentState(last_zone="extreme_fear", last_alerted_score=22.0, last_alerted_zone="extreme_fear"),
            settings,
        )
        self.assertFalse(decision.should_alert)

    def test_realert_when_extreme_fear_deepens_past_drift(self) -> None:
        settings = _make_settings(extreme_drift_realert=5.0)
        decision = evaluate_alert(
            _make_report(16.5),
            AgentState(last_zone="extreme_fear", last_alerted_score=22.0, last_alerted_zone="extreme_fear"),
            settings,
        )
        self.assertTrue(decision.should_alert)

    def test_no_alert_in_neutral_zone(self) -> None:
        settings = _make_settings()
        decision = evaluate_alert(_make_report(52.0), AgentState(), settings)
        self.assertFalse(decision.should_alert)

    @patch("fear_greed_agent.indicators.requests.get")
    def test_fetch_compiles_all_seven_indicators(self, mock_get: MagicMock) -> None:
        payload = {
            "fear_and_greed": {
                "score": 21.5,
                "rating": "extreme fear",
                "timestamp": "2026-12-19T14:00:00+00:00",
                "previous_close": 26.0,
                "previous_1_week": 38.0,
                "previous_1_month": 54.0,
                "previous_1_year": 62.0,
            },
            "market_momentum_sp125": {"data": [{"x": 1, "y": 5400.0}]},
            "market_volatility_vix_50": {"data": [{"x": 1, "y": 17.2}]},
        }
        scores = [15.0, 20.0, 25.0, 18.0, 22.0, 24.0, 26.5]
        for (key, _, _), score in zip(INDICATOR_SPECS, scores):
            payload[key] = {
                "score": score,
                "rating": "extreme fear" if score < 25 else "fear",
                "timestamp": 1734616800000,
                "data": [{"x": 1, "y": 100.0}, {"x": 2, "y": 101.5}],
            }

        mock_resp = MagicMock()
        mock_resp.json.return_value = payload
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        report = fetch_fear_greed_report()
        self.assertEqual(len(report.indicators), 7)
        self.assertEqual(report.zone, "extreme_fear")
        self.assertAlmostEqual(report.compiled_score, round(sum(scores) / 7, 2))
        self.assertEqual(report.indicators[0].reference_value, 5400.0)

    def test_email_formatting_contains_all_indicators(self) -> None:
        report = _make_report(19.0)
        analysis = AnalysisResult(text="Sample Gemini brief.", used_gemini=True, model="gemini-2.5-flash")
        subject = build_email_subject(report)
        plain = build_plain_text_body(report, analysis, "Entered Extreme Fear")
        html_body = build_html_body(report, analysis, "Entered Extreme Fear")

        self.assertIn("[ALERT]", subject)
        self.assertIn("Extreme Fear", subject)
        for _, name, _ in INDICATOR_SPECS:
            self.assertIn(name, plain)
            self.assertIn(name, html_body)

    @patch("fear_greed_agent.indicators.requests.get")
    def test_fetch_history_and_generate_plots(self, mock_get: MagicMock) -> None:
        timestamps = [1766102400000, 1766361600000, 1766448000000]
        payload = {
            "fear_and_greed": {
                "score": 40.4,
                "rating": "fear",
                "previous_close": 32.0,
            }
        }
        for _, source_key, _ in HISTORICAL_SERIES_MAP:
            payload[source_key] = {
                "score": 40.0,
                "rating": "fear",
                "data": [{"x": ts, "y": 10.0 + idx} for idx, ts in enumerate(timestamps)],
            }

        mock_resp = MagicMock()
        mock_resp.json.return_value = payload
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        history = fetch_fear_greed_history(months=12)
        self.assertIsInstance(history, HistoricalDataset)
        self.assertEqual(len(history.dates), 3)
        self.assertEqual(len(history.series["composite"]), 3)

        with tempfile.TemporaryDirectory() as tmpdir:
            artifacts = generate_plots(months=12, output_dir=Path(tmpdir), dataset=history)
            self.assertTrue(artifacts.html_path.exists())
            self.assertTrue(artifacts.svg_path.exists())
            html_text = artifacts.html_path.read_text(encoding="utf-8")
            svg_text = artifacts.svg_path.read_text(encoding="utf-8")
            self.assertIn("Market Momentum", html_text)
            self.assertIn("Junk Bond Demand", svg_text)
            self.assertIn("<svg", svg_text)


if __name__ == "__main__":
    unittest.main()
