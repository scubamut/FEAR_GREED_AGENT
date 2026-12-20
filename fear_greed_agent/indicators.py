"""Fetch and compile the 7 US stock market Fear & Greed indicators."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

CNN_FEAR_GREED_URL = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://edition.cnn.com/markets/fear-and-greed",
    "Origin": "https://edition.cnn.com",
}

INDICATOR_SPECS: tuple[tuple[str, str, str], ...] = (
    (
        "market_momentum_sp500",
        "Market Momentum",
        "S&P 500 vs. its 125-day moving average",
    ),
    (
        "stock_price_strength",
        "Stock Price Strength",
        "NYSE net new 52-week highs vs. 52-week lows",
    ),
    (
        "stock_price_breadth",
        "Stock Price Breadth",
        "McClellan Volume Summation Index (advancing vs. declining volume)",
    ),
    (
        "put_call_options",
        "Put and Call Options",
        "5-day average CBOE equity put/call ratio",
    ),
    (
        "market_volatility_vix",
        "Market Volatility",
        "CBOE VIX vs. its 50-day moving average",
    ),
    (
        "safe_haven_demand",
        "Safe Haven Demand",
        "20-day stock returns minus 20-day Treasury bond returns",
    ),
    (
        "junk_bond_demand",
        "Junk Bond Demand",
        "Yield spread between high-yield (junk) and investment-grade bonds",
    ),
)


@dataclass
class IndicatorSnapshot:
    """Normalized reading for one of the 7 Fear & Greed indicators."""

    key: str
    name: str
    description: str
    score: float
    rating: str
    raw_value: float | None
    previous_value: float | None
    reference_value: float | None
    timestamp: str | None


@dataclass
class FearGreedReport:
    """Compiled Fear & Greed snapshot combining all 7 indicators."""

    fetched_at: str
    market_timestamp: str | None
    compiled_score: float
    cnn_headline_score: float | None
    rating: str
    zone: str
    previous_close: float | None
    previous_1_week: float | None
    previous_1_month: float | None
    previous_1_year: float | None
    indicators: list[IndicatorSnapshot]
    source: str = "CNN Fear & Greed Index (7-Indicator Compilation)"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def classify_score(
    score: float,
    fear_threshold: float = 25.0,
    greed_threshold: float = 75.0,
) -> tuple[str, str]:
    """Return (zone_code, human_rating) for a 0-100 score."""
    if score < fear_threshold:
        return "extreme_fear", "Extreme Fear"
    if score < 45.0:
        return "fear", "Fear"
    if score <= 55.0:
        return "neutral", "Neutral"
    if score <= greed_threshold:
        return "greed", "Greed"
    return "extreme_greed", "Extreme Greed"


def _format_timestamp(ts: Any) -> str | None:
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        # CNN timestamps can be in milliseconds or seconds
        seconds = ts / 1000.0 if ts > 1e11 else float(ts)
        return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat()
    return str(ts)


def _extract_latest_series_values(section: dict[str, Any]) -> tuple[float | None, float | None]:
    series = section.get("data")
    if not isinstance(series, list) or not series:
        return None, None
    latest = series[-1].get("y") if isinstance(series[-1], dict) else None
    previous = series[-2].get("y") if len(series) >= 2 and isinstance(series[-2], dict) else None
    return (
        round(float(latest), 4) if latest is not None else None,
        round(float(previous), 4) if previous is not None else None,
    )


def _extract_reference_value(payload: dict[str, Any], indicator_key: str) -> float | None:
    reference_map = {
        "market_momentum_sp500": "market_momentum_sp125",
        "market_volatility_vix": "market_volatility_vix_50",
    }
    ref_key = reference_map.get(indicator_key)
    if not ref_key:
        return None
    ref_section = payload.get(ref_key)
    if not isinstance(ref_section, dict):
        return None
    latest, _ = _extract_latest_series_values(ref_section)
    return latest


def fetch_fear_greed_report(
    fear_threshold: float = 25.0,
    greed_threshold: float = 75.0,
    timeout: int = 20,
) -> FearGreedReport:
    """Fetch CNN's 7 Fear & Greed indicators and compile an equal-weighted index."""
    response = requests.get(
        CNN_FEAR_GREED_URL,
        headers=REQUEST_HEADERS,
        timeout=timeout,
    )
    response.raise_for_status()
    payload = response.json()

    indicators: list[IndicatorSnapshot] = []
    missing_keys: list[str] = []

    for key, name, description in INDICATOR_SPECS:
        section = payload.get(key)
        if not isinstance(section, dict) or section.get("score") is None:
            missing_keys.append(key)
            continue

        score = round(float(section["score"]), 2)
        _, fallback_rating = classify_score(score, fear_threshold, greed_threshold)
        rating_raw = str(section.get("rating") or fallback_rating).strip().title()
        raw_val, prev_val = _extract_latest_series_values(section)
        ref_val = _extract_reference_value(payload, key)

        indicators.append(
            IndicatorSnapshot(
                key=key,
                name=name,
                description=description,
                score=score,
                rating=rating_raw,
                raw_value=raw_val,
                previous_value=prev_val,
                reference_value=ref_val,
                timestamp=_format_timestamp(section.get("timestamp")),
            )
        )

    if len(indicators) != len(INDICATOR_SPECS):
        raise RuntimeError(
            f"Expected all 7 indicators from CNN payload, missing: {missing_keys}"
        )

    compiled_score = round(sum(ind.score for ind in indicators) / len(indicators), 2)

    headline = payload.get("fear_and_greed", {})
    cnn_score = (
        round(float(headline["score"]), 2)
        if isinstance(headline, dict) and headline.get("score") is not None
        else None
    )

    # Use CNN's headline score if present; otherwise our equal-weighted 7-indicator average
    effective_score = cnn_score if cnn_score is not None else compiled_score
    zone, rating = classify_score(effective_score, fear_threshold, greed_threshold)

    def _opt_round(val: Any) -> float | None:
        return round(float(val), 2) if val is not None else None

    return FearGreedReport(
        fetched_at=datetime.now(timezone.utc).isoformat(),
        market_timestamp=_format_timestamp(headline.get("timestamp")) if isinstance(headline, dict) else None,
        compiled_score=compiled_score,
        cnn_headline_score=cnn_score,
        rating=rating,
        zone=zone,
        previous_close=_opt_round(headline.get("previous_close")) if isinstance(headline, dict) else None,
        previous_1_week=_opt_round(headline.get("previous_1_week")) if isinstance(headline, dict) else None,
        previous_1_month=_opt_round(headline.get("previous_1_month")) if isinstance(headline, dict) else None,
        previous_1_year=_opt_round(headline.get("previous_1_year")) if isinstance(headline, dict) else None,
        indicators=indicators,
    )


HISTORICAL_SERIES_MAP: tuple[tuple[str, str, int], ...] = (
    ("composite", "fear_and_greed_historical", 1),
    ("sp500", "market_momentum_sp500", 1),
    ("sp125", "market_momentum_sp125", 1),
    ("strength", "stock_price_strength", 2),
    ("breadth", "stock_price_breadth", 1),
    ("put_call", "put_call_options", 3),
    ("vix", "market_volatility_vix", 2),
    ("vix50", "market_volatility_vix_50", 2),
    ("safe_haven", "safe_haven_demand", 2),
    ("junk_bond", "junk_bond_demand", 2),
)


@dataclass
class HistoricalDataset:
    """Aligned daily historical time series for the composite index and all 7 indicators."""

    months: int
    start_date: str
    end_date: str
    dates: list[str]
    series: dict[str, list[float | None]]
    headline: dict[str, Any]
    scores: dict[str, dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def fetch_fear_greed_history(
    months: int = 12,
    timeout: int = 20,
) -> HistoricalDataset:
    """Fetch daily historical series for the Fear & Greed Index and all 7 indicators."""
    if months < 1:
        raise ValueError(f"months must be >= 1, got {months}")

    start_dt = datetime.now(timezone.utc) - timedelta(days=int(round(months * 30.5)))
    start_str = start_dt.strftime("%Y-%m-%d")
    url = f"{CNN_FEAR_GREED_URL}/{start_str}"

    response = requests.get(url, headers=REQUEST_HEADERS, timeout=timeout)
    response.raise_for_status()
    payload = response.json()

    date_maps: dict[str, dict[str, float]] = {}
    all_dates: set[str] = set()

    for alias, source_key, decimals in HISTORICAL_SERIES_MAP:
        section = payload.get(source_key)
        series_points = section.get("data", []) if isinstance(section, dict) else []
        mapped: dict[str, float] = {}
        for pt in series_points:
            if not isinstance(pt, dict) or pt.get("x") is None or pt.get("y") is None:
                continue
            ts = float(pt["x"])
            seconds = ts / 1000.0 if ts > 1e11 else ts
            day = datetime.fromtimestamp(seconds, tz=timezone.utc).strftime("%Y-%m-%d")
            mapped[day] = round(float(pt["y"]), decimals)
        date_maps[alias] = mapped
        all_dates.update(mapped.keys())

    dates = sorted(all_dates)
    if not dates:
        raise RuntimeError(f"No historical time-series data returned from {url}")

    aligned_series = {
        alias: [date_maps[alias].get(day) for day in dates]
        for alias, _, _ in HISTORICAL_SERIES_MAP
    }

    raw_headline = payload.get("fear_and_greed", {})
    headline = {
        k: round(float(v), 1) if isinstance(v, (int, float)) else v
        for k, v in raw_headline.items()
    } if isinstance(raw_headline, dict) else {}

    scores: dict[str, dict[str, Any]] = {}
    for key, _, _ in INDICATOR_SPECS:
        section = payload.get(key)
        if isinstance(section, dict) and section.get("score") is not None:
            scores[key] = {
                "score": round(float(section["score"]), 1),
                "rating": str(section.get("rating") or "").strip().lower(),
            }

    return HistoricalDataset(
        months=months,
        start_date=dates[0],
        end_date=dates[-1],
        dates=dates,
        series=aligned_series,
        headline=headline,
        scores=scores,
    )
