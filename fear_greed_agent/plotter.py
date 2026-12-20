"""Generate interactive HTML and standalone SVG plots for all 7 Fear & Greed indicators."""

from __future__ import annotations

import argparse
import html
import json
import sys
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fear_greed_agent.config import PROJECT_ROOT
from fear_greed_agent.indicators import HistoricalDataset, fetch_fear_greed_history

INDICATOR_PLOT_META: list[dict[str, Any]] = [
    {
        "id": "sp500",
        "scoreKey": "market_momentum_sp500",
        "title": "1. Market Momentum",
        "subtitle": "S&P 500 vs. 125-day moving average",
        "overlayId": "sp125",
        "overlayLabel": "125D MA",
        "color": "#3B82F6",
        "unit": "",
        "decimals": 1,
        "zeroLine": False,
    },
    {
        "id": "strength",
        "scoreKey": "stock_price_strength",
        "title": "2. Stock Price Strength",
        "subtitle": "NYSE net 52-week highs vs. lows (%)",
        "color": "#10B981",
        "unit": "%",
        "decimals": 2,
        "zeroLine": True,
    },
    {
        "id": "breadth",
        "scoreKey": "stock_price_breadth",
        "title": "3. Stock Price Breadth",
        "subtitle": "McClellan Volume Summation Index",
        "color": "#8B5CF6",
        "unit": "",
        "decimals": 1,
        "zeroLine": False,
    },
    {
        "id": "put_call",
        "scoreKey": "put_call_options",
        "title": "4. Put & Call Options",
        "subtitle": "5-day CBOE equity put/call ratio (higher = fear)",
        "color": "#F59E0B",
        "unit": "",
        "decimals": 3,
        "zeroLine": False,
    },
    {
        "id": "vix",
        "scoreKey": "market_volatility_vix",
        "title": "5. Market Volatility (VIX)",
        "subtitle": "CBOE VIX vs. 50-day moving average (higher = fear)",
        "overlayId": "vix50",
        "overlayLabel": "50D MA",
        "color": "#EF4444",
        "unit": "",
        "decimals": 2,
        "zeroLine": False,
    },
    {
        "id": "safe_haven",
        "scoreKey": "safe_haven_demand",
        "title": "6. Safe Haven Demand",
        "subtitle": "20-day stock minus Treasury return (%)",
        "color": "#06B6D4",
        "unit": "%",
        "decimals": 2,
        "zeroLine": True,
    },
    {
        "id": "junk_bond",
        "scoreKey": "junk_bond_demand",
        "title": "7. Junk Bond Demand",
        "subtitle": "High-yield vs. IG bond yield spread (%) (higher = fear)",
        "color": "#EC4899",
        "unit": "%",
        "decimals": 2,
        "zeroLine": False,
    },
]


@dataclass(frozen=True)
class PlotArtifacts:
    """Paths to generated interactive HTML and static SVG charts."""

    html_path: Path
    svg_path: Path
    start_date: str
    end_date: str
    trading_days: int


def _rating_color(rating: str) -> str:
    r = (rating or "").lower()
    if "extreme fear" in r:
        return "#DC2626"
    if "fear" in r:
        return "#EA580C"
    if "extreme greed" in r:
        return "#059669"
    if "greed" in r:
        return "#16A34A"
    return "#64748B"


def _fmt_num(val: float | None, decimals: int, unit: str = "") -> str:
    if val is None:
        return "—"
    return f"{val:.{decimals}f}{unit}"


def _build_svg_panel(
    x0: float,
    y0: float,
    w: float,
    h: float,
    title: str,
    subtitle: str,
    badge_text: str,
    badge_color: str,
    dates: list[str],
    values: list[float | None],
    line_color: str,
    decimals: int,
    unit: str = "",
    overlay: list[float | None] | None = None,
    zero_line: bool = False,
    fear_greed_bands: bool = False,
    fear_threshold: float = 25.0,
    greed_threshold: float = 75.0,
) -> str:
    pad_l, pad_r, pad_t, pad_b = 56.0, 18.0, 56.0, 30.0
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    n = len(dates)

    if fear_greed_bands:
        min_v, max_v = 0.0, 100.0
    else:
        valid = [v for v in values if v is not None]
        if overlay:
            valid.extend(v for v in overlay if v is not None)
        if zero_line:
            valid.append(0.0)
        raw_min = min(valid) if valid else 0.0
        raw_max = max(valid) if valid else 1.0
        span = (raw_max - raw_min) or 1.0
        min_v = raw_min - span * 0.08
        max_v = raw_max + span * 0.08

    def x_at(i: int) -> float:
        return x0 + pad_l + (plot_w / 2.0 if n <= 1 else (i / (n - 1)) * plot_w)

    def y_at(v: float) -> float:
        return y0 + pad_t + ((max_v - v) / (max_v - min_v)) * plot_h

    def polyline_points(seq: list[float | None]) -> str:
        pts = [
            f"{x_at(i):.1f},{y_at(v):.1f}"
            for i, v in enumerate(seq)
            if v is not None
        ]
        return " ".join(pts)

    parts: list[str] = [
        f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:.1f}" height="{h:.1f}" '
        f'rx="10" fill="#1E293B" stroke="#334155" stroke-width="1"/>',
        f'<text x="{x0 + 14:.1f}" y="{y0 + 22:.1f}" font-size="14" font-weight="700" fill="#F8FAFC">'
        f'{html.escape(title)}</text>',
        f'<text x="{x0 + 14:.1f}" y="{y0 + 39:.1f}" font-size="11" fill="#94A3B8">'
        f'{html.escape(subtitle)}</text>',
    ]

    if badge_text:
        bw = max(92.0, len(badge_text) * 7.0 + 16.0)
        bx = x0 + w - bw - 14.0
        parts.append(
            f'<rect x="{bx:.1f}" y="{y0 + 10:.1f}" width="{bw:.1f}" height="22" rx="11" '
            f'fill="{badge_color}" fill-opacity="0.2" stroke="{badge_color}" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{bx + bw / 2:.1f}" y="{y0 + 25:.1f}" text-anchor="middle" '
            f'font-size="11" font-weight="700" fill="{badge_color}">{html.escape(badge_text)}</text>'
        )

    if fear_greed_bands:
        y_greed = y_at(greed_threshold)
        y_fear = y_at(fear_threshold)
        parts.append(
            f'<rect x="{x0 + pad_l:.1f}" y="{y0 + pad_t:.1f}" width="{plot_w:.1f}" '
            f'height="{max(0.0, y_greed - (y0 + pad_t)):.1f}" fill="#10B981" fill-opacity="0.12"/>'
        )
        parts.append(
            f'<rect x="{x0 + pad_l:.1f}" y="{y_fear:.1f}" width="{plot_w:.1f}" '
            f'height="{max(0.0, (y0 + pad_t + plot_h) - y_fear):.1f}" fill="#EF4444" fill-opacity="0.12"/>'
        )
        parts.append(
            f'<line x1="{x0 + pad_l:.1f}" y1="{y_greed:.1f}" x2="{x0 + pad_l + plot_w:.1f}" y2="{y_greed:.1f}" '
            f'stroke="#10B981" stroke-dasharray="4,4" stroke-width="1"/>'
        )
        parts.append(
            f'<line x1="{x0 + pad_l:.1f}" y1="{y_fear:.1f}" x2="{x0 + pad_l + plot_w:.1f}" y2="{y_fear:.1f}" '
            f'stroke="#EF4444" stroke-dasharray="4,4" stroke-width="1"/>'
        )

    ticks = (
        [0.0, 25.0, 50.0, 75.0, 100.0]
        if fear_greed_bands
        else [min_v, min_v + (max_v - min_v) / 3.0, min_v + 2.0 * (max_v - min_v) / 3.0, max_v]
    )
    for t in ticks:
        yt = y_at(t)
        parts.append(
            f'<line x1="{x0 + pad_l:.1f}" y1="{yt:.1f}" x2="{x0 + pad_l + plot_w:.1f}" y2="{yt:.1f}" '
            f'stroke="#334155" stroke-width="1"/>'
        )
        lbl = f"{t:.0f}" if abs(t) >= 1000 or fear_greed_bands else f"{t:.{min(decimals, 2)}f}"
        parts.append(
            f'<text x="{x0 + pad_l - 8:.1f}" y="{yt + 4:.1f}" text-anchor="end" '
            f'font-size="11" font-family="Consolas,monospace" fill="#94A3B8">{lbl}</text>'
        )

    if zero_line and min_v < 0.0 < max_v:
        y_zero = y_at(0.0)
        parts.append(
            f'<line x1="{x0 + pad_l:.1f}" y1="{y_zero:.1f}" x2="{x0 + pad_l + plot_w:.1f}" y2="{y_zero:.1f}" '
            f'stroke="#94A3B8" stroke-dasharray="4,4" stroke-width="1"/>'
        )

    tick_count = min(5, max(2, n))
    for k in range(tick_count):
        idx = round((k / (tick_count - 1)) * (n - 1)) if tick_count > 1 else 0
        xt = x_at(idx)
        anchor = "start" if k == 0 else ("end" if k == tick_count - 1 else "middle")
        parts.append(
            f'<text x="{xt:.1f}" y="{y0 + pad_t + plot_h + 18:.1f}" text-anchor="{anchor}" '
            f'font-size="11" font-family="Consolas,monospace" fill="#94A3B8">{dates[idx][2:7]}</text>'
        )

    if overlay:
        ov_pts = polyline_points(overlay)
        if ov_pts:
            parts.append(
                f'<polyline fill="none" stroke="#94A3B8" stroke-width="1.5" '
                f'stroke-dasharray="5,4" points="{ov_pts}"/>'
            )

    main_pts = polyline_points(values)
    if main_pts:
        parts.append(
            f'<polyline fill="none" stroke="{line_color}" stroke-width="2" '
            f'stroke-linejoin="round" points="{main_pts}"/>'
        )

    # Latest point dot + value label
    for i in range(n - 1, -1, -1):
        if values[i] is not None:
            lx, ly = x_at(i), y_at(values[i])
            parts.append(
                f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.5" fill="{line_color}" '
                f'stroke="#0F172A" stroke-width="1.5"/>'
            )
            latest_lbl = _fmt_num(values[i], decimals, unit)
            parts.append(
                f'<text x="{x0 + w - 14:.1f}" y="{y0 + 42:.1f}" text-anchor="end" '
                f'font-size="11" font-family="Consolas,monospace" fill="#E2E8F0">Latest: {latest_lbl}</text>'
            )
            break

    return "\n  ".join(parts)


def render_svg_dashboard(
    dataset: HistoricalDataset,
    fear_threshold: float = 25.0,
    greed_threshold: float = 75.0,
) -> str:
    """Render all 8 charts (Composite + 7 indicators) into a single crisp SVG image."""
    width = 1240.0
    margin = 24.0
    gap = 18.0
    header_h = 62.0
    hero_h = 260.0
    card_w = (width - 2 * margin - gap) / 2.0
    card_h = 225.0
    rows = 4
    height = margin + header_h + hero_h + gap + rows * card_h + (rows - 1) * gap + margin

    headline_score = dataset.headline.get("score")
    headline_rating = str(dataset.headline.get("rating") or "").title()
    hero_badge = (
        f"{headline_score:.1f} · {headline_rating}"
        if isinstance(headline_score, (int, float))
        else headline_rating
    )

    elements: list[str] = [
        f'<rect width="{width:.0f}" height="{height:.0f}" fill="#0F172A"/>',
        f'<text x="{margin:.0f}" y="{margin + 24:.0f}" font-size="22" font-weight="800" fill="#F8FAFC">'
        f'US Market Fear &amp; Greed — {dataset.months}-Month 7-Indicator Dashboard</text>',
        f'<text x="{margin:.0f}" y="{margin + 46:.0f}" font-size="12" fill="#94A3B8">'
        f'{html.escape(dataset.start_date)} to {html.escape(dataset.end_date)} ({len(dataset.dates)} trading days) '
        f'• Alert thresholds: &lt;{fear_threshold:.0f} Extreme Fear / &gt;{greed_threshold:.0f} Extreme Greed</text>',
    ]

    hero_y = margin + header_h
    elements.append(
        _build_svg_panel(
            x0=margin,
            y0=hero_y,
            w=width - 2 * margin,
            h=hero_h,
            title="Compiled Fear & Greed Index (0–100)",
            subtitle="Equal-weighted composite of the 7 underlying stock market sentiment indicators",
            badge_text=hero_badge,
            badge_color=_rating_color(headline_rating),
            dates=dataset.dates,
            values=dataset.series["composite"],
            line_color="#38BDF8",
            decimals=1,
            fear_greed_bands=True,
            fear_threshold=fear_threshold,
            greed_threshold=greed_threshold,
        )
    )

    grid_top = hero_y + hero_h + gap
    for idx, meta in enumerate(INDICATOR_PLOT_META):
        col = idx % 2
        row = idx // 2
        cx = margin + col * (card_w + gap)
        cy = grid_top + row * (card_h + gap)
        sc = dataset.scores.get(meta["scoreKey"], {})
        rating = str(sc.get("rating") or "").title()
        score_val = sc.get("score")
        badge = f"{score_val:.1f} · {rating}" if isinstance(score_val, (int, float)) else rating
        overlay_seq = dataset.series.get(meta["overlayId"]) if meta.get("overlayId") else None

        elements.append(
            _build_svg_panel(
                x0=cx,
                y0=cy,
                w=card_w,
                h=card_h,
                title=meta["title"],
                subtitle=meta["subtitle"],
                badge_text=badge,
                badge_color=_rating_color(rating),
                dates=dataset.dates,
                values=dataset.series[meta["id"]],
                line_color=meta["color"],
                decimals=meta["decimals"],
                unit=meta["unit"],
                overlay=overlay_seq,
                zero_line=meta["zeroLine"],
            )
        )

    body = "\n  ".join(elements)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'width="{width:.0f}" height="{height:.0f}" font-family="Segoe UI, Arial, sans-serif">\n'
        f'  {body}\n'
        f'</svg>\n'
    )


def render_html_dashboard(
    dataset: HistoricalDataset,
    fear_threshold: float = 25.0,
    greed_threshold: float = 75.0,
) -> str:
    """Render a self-contained offline interactive HTML dashboard (zero CDN dependencies)."""
    payload_json = json.dumps(
        {
            "months": dataset.months,
            "dates": dataset.dates,
            "series": dataset.series,
            "headline": dataset.headline,
            "scores": dataset.scores,
            "fearThreshold": fear_threshold,
            "greedThreshold": greed_threshold,
        },
        separators=(",", ":"),
    )
    meta_json = json.dumps(INDICATOR_PLOT_META, separators=(",", ":"))
    title_str = f"US Market Fear & Greed — {dataset.months}-Month 7-Indicator Plots"

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(title_str)}</title>
  <style>
    :root {{
      --bg: #0f172a;
      --card: #1e293b;
      --border: #334155;
      --fg: #f8fafc;
      --muted: #94a3b8;
      --primary: #38bdf8;
      --primary-fg: #0f172a;
      --err: #ef4444;
      --warn: #f97316;
      --ok: #10b981;
    }}
    [data-theme="light"] {{
      --bg: #f8fafc;
      --card: #ffffff;
      --border: #e2e8f0;
      --fg: #0f172a;
      --muted: #64748b;
      --primary: #2563eb;
      --primary-fg: #ffffff;
      --err: #dc2626;
      --warn: #ea580c;
      --ok: #059669;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--fg);
      font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
      font-size: 14px;
      line-height: 1.45;
    }}
    .wrap {{ max-width: 1280px; margin: 0 auto; padding: 20px 18px 32px; }}
    header {{
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
      gap: 12px; padding-bottom: 16px; border-bottom: 1px solid var(--border); margin-bottom: 18px;
    }}
    h1 {{ margin: 0; font-size: 20px; font-weight: 700; }}
    h2 {{ margin: 0; font-size: 15px; font-weight: 600; }}
    h3 {{ margin: 0; font-size: 14px; font-weight: 600; }}
    .sub {{ font-size: 12px; color: var(--muted); margin-top: 3px; }}
    .row {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
    .controls {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
    .btn-group {{
      display: inline-flex; background: var(--card); border: 1px solid var(--border);
      border-radius: 8px; padding: 2px;
    }}
    button {{
      cursor: pointer; border: none; background: transparent; color: var(--muted);
      font-size: 12px; font-weight: 600; padding: 5px 10px; border-radius: 6px;
    }}
    button.active {{ background: var(--primary); color: var(--primary-fg); }}
    .pill {{
      padding: 5px 10px; border-radius: 8px; background: var(--card);
      border: 1px solid var(--border); font-family: Consolas, monospace; font-size: 12px;
      color: var(--muted);
    }}
    .badge {{
      display: inline-flex; align-items: center; padding: 2px 10px; border-radius: 999px;
      font-size: 12px; font-weight: 700; white-space: nowrap;
    }}
    .card {{
      background: var(--card); border: 1px solid var(--border);
      border-radius: 12px; padding: 16px;
    }}
    .card-head {{
      display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between;
      gap: 8px; margin-bottom: 8px;
    }}
    .stats {{
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
      gap: 8px; font-family: Consolas, monospace; font-size: 12px; margin-bottom: 6px;
    }}
    .grid {{
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px; margin-top: 16px;
    }}
    @media (max-width: 820px) {{ .grid {{ grid-template-columns: 1fr; }} }}
    canvas {{ width: 100%; display: block; cursor: crosshair; }}
    footer {{
      margin-top: 22px; padding-top: 12px; border-top: 1px solid var(--border);
      display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px;
      font-size: 12px; color: var(--muted);
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <div class="row">
          <h1>{html.escape(title_str)}</h1>
          <span id="headline-badge" class="badge"></span>
        </div>
        <div class="sub">
          {len(dataset.dates)} trading days ({html.escape(dataset.start_date)} to {html.escape(dataset.end_date)}) &bull; Hover any chart to sync dates across all 8 plots
        </div>
      </div>
      <div class="controls">
        <div class="btn-group" role="group" aria-label="Time range">
          <button data-range="22" class="range-btn">1M</button>
          <button data-range="63" class="range-btn">3M</button>
          <button data-range="126" class="range-btn">6M</button>
          <button data-range="{len(dataset.dates)}" class="range-btn active">{dataset.months}M</button>
        </div>
        <button id="theme-toggle" class="pill" style="cursor:pointer;">Light / Dark</button>
        <span id="hover-date-pill" class="pill">{html.escape(dataset.end_date)}</span>
      </div>
    </header>

    <section class="card">
      <div class="card-head">
        <div>
          <h2>Compiled Fear &amp; Greed Index (0–100)</h2>
          <div class="sub">
            Equal-weighted composite &bull; Alert thresholds at &lt;{fear_threshold:.0f} (Extreme Fear) and &gt;{greed_threshold:.0f} (Extreme Greed)
          </div>
        </div>
        <div class="stats" style="margin:0;">
          <strong id="readout-composite" style="font-size:14px;">—</strong>
          <span id="stats-composite" style="color:var(--muted);"></span>
        </div>
      </div>
      <canvas id="canvas-composite" style="height:230px;"></canvas>
    </section>

    <section style="margin-top:20px;">
      <div class="row" style="justify-content:space-between;">
        <h2>The 7 Underlying Indicators</h2>
        <span class="sub">Dashed lines show moving averages (125D / 50D) or zero baseline</span>
      </div>
      <div id="indicator-grid" class="grid"></div>
    </section>

    <footer>
      <span>Data source: CNN Fear &amp; Greed Index (daily market close series)</span>
      <span>Informational market sentiment visualization — not financial advice</span>
    </footer>
  </div>

  <script>
    const DATA = {payload_json};
    const INDICATORS = {meta_json};
    let activeRange = DATA.dates.length;
    let hoverIdx = null;

    function cssVar(name) {{
      return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    }}
    function titleCase(s) {{ return (s || "").replace(/\\b\\w/g, (c) => c.toUpperCase()); }}
    function fmt(v, dec, unit) {{ return (v === null || v === undefined) ? "—" : `${{Number(v).toFixed(dec)}}${{unit || ""}}`; }}
    function ratingColor(r) {{
      const s = (r || "").toLowerCase();
      if (s.includes("extreme fear")) return "#ef4444";
      if (s.includes("fear")) return "#f97316";
      if (s.includes("extreme greed")) return "#10b981";
      if (s.includes("greed")) return "#22c55e";
      return "#94a3b8";
    }}
    function styleBadge(el, text, rating) {{
      const c = ratingColor(rating);
      el.textContent = text;
      el.style.color = c;
      el.style.backgroundColor = c + "26";
      el.style.border = "1px solid " + c + "66";
    }}

    function buildCards() {{
      const grid = document.getElementById("indicator-grid");
      grid.innerHTML = "";
      for (const ind of INDICATORS) {{
        const sc = DATA.scores[ind.scoreKey] || {{}};
        const card = document.createElement("article");
        card.className = "card";
        card.innerHTML = `
          <div class="card-head">
            <div>
              <h3>${{ind.title}}</h3>
              <div class="sub">${{ind.subtitle}}</div>
            </div>
            <span id="badge-${{ind.id}}" class="badge"></span>
          </div>
          <div class="stats">
            <strong id="readout-${{ind.id}}">—</strong>
            <span id="stats-${{ind.id}}" style="color:var(--muted);">—</span>
          </div>
          <canvas id="canvas-${{ind.id}}" style="height:180px;"></canvas>
        `;
        grid.appendChild(card);
        const badgeText = sc.score !== undefined ? `${{sc.score}} · ${{titleCase(sc.rating)}}` : titleCase(sc.rating);
        styleBadge(document.getElementById("badge-" + ind.id), badgeText, sc.rating);
      }}
    }}

    function drawChart(canvas, opts) {{
      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      const width = Math.max(260, Math.floor(rect.width));
      const height = Math.floor(rect.height);
      if (canvas.width !== width * dpr || canvas.height !== height * dpr) {{
        canvas.width = width * dpr;
        canvas.height = height * dpr;
      }}
      const ctx = canvas.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      const pad = {{ top: 12, right: 14, bottom: 26, left: 54 }};
      const plotW = width - pad.left - pad.right;
      const plotH = height - pad.top - pad.bottom;
      const {{ dates, values, overlay, fixedMin, fixedMax, lineColor, zeroLine, fearGreedBands, decimals }} = opts;
      const n = dates.length;

      let minV = fixedMin, maxV = fixedMax;
      if (minV === undefined || maxV === undefined) {{
        const all = values.filter((v) => v !== null && v !== undefined);
        if (overlay) overlay.forEach((v) => {{ if (v !== null && v !== undefined) all.push(v); }});
        if (zeroLine) all.push(0);
        const rMin = Math.min(...all), rMax = Math.max(...all), span = (rMax - rMin) || 1;
        minV = rMin - span * 0.08;
        maxV = rMax + span * 0.08;
      }}
      const xAt = (i) => pad.left + (n <= 1 ? plotW / 2 : (i / (n - 1)) * plotW);
      const yAt = (v) => pad.top + ((maxV - v) / (maxV - minV)) * plotH;
      const borderCol = cssVar("--border"), mutedCol = cssVar("--muted"), fgCol = cssVar("--fg");

      if (fearGreedBands) {{
        const yG = yAt(DATA.greedThreshold), yF = yAt(DATA.fearThreshold);
        ctx.fillStyle = "rgba(16,185,129,0.11)";
        ctx.fillRect(pad.left, pad.top, plotW, yG - pad.top);
        ctx.fillStyle = "rgba(239,68,68,0.11)";
        ctx.fillRect(pad.left, yF, plotW, pad.top + plotH - yF);
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = cssVar("--ok");
        ctx.beginPath(); ctx.moveTo(pad.left, yG); ctx.lineTo(pad.left + plotW, yG); ctx.stroke();
        ctx.strokeStyle = cssVar("--err");
        ctx.beginPath(); ctx.moveTo(pad.left, yF); ctx.lineTo(pad.left + plotW, yF); ctx.stroke();
        ctx.restore();
      }}

      const ticks = fearGreedBands ? [0, 25, 50, 75, 100] : [minV, minV + (maxV - minV) / 3, minV + 2 * (maxV - minV) / 3, maxV];
      ctx.font = "12px Consolas, monospace";
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      for (const t of ticks) {{
        const y = yAt(t);
        ctx.strokeStyle = borderCol;
        ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(pad.left + plotW, y); ctx.stroke();
        ctx.fillStyle = mutedCol;
        const lbl = Math.abs(t) >= 1000 || fearGreedBands ? t.toFixed(0) : t.toFixed(Math.min(decimals, 2));
        ctx.fillText(lbl, pad.left - 6, y);
      }}

      if (zeroLine && minV < 0 && maxV > 0) {{
        const y0 = yAt(0);
        ctx.save(); ctx.setLineDash([4, 4]); ctx.strokeStyle = mutedCol;
        ctx.beginPath(); ctx.moveTo(pad.left, y0); ctx.lineTo(pad.left + plotW, y0); ctx.stroke();
        ctx.restore();
      }}

      const xTicks = width < 420 ? 3 : 5;
      ctx.textAlign = "center"; ctx.textBaseline = "top"; ctx.fillStyle = mutedCol;
      for (let k = 0; k < xTicks; k++) {{
        const idx = Math.round((k / (xTicks - 1)) * (n - 1));
        const x = xAt(idx);
        const ax = k === 0 ? Math.max(pad.left + 18, x) : (k === xTicks - 1 ? Math.min(width - 22, x) : x);
        ctx.fillText(dates[idx].slice(2, 7), ax, pad.top + plotH + 7);
      }}

      if (overlay) {{
        ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = mutedCol; ctx.lineWidth = 1.5;
        ctx.beginPath();
        let st = false;
        for (let i = 0; i < n; i++) {{
          if (overlay[i] === null || overlay[i] === undefined) continue;
          const x = xAt(i), y = yAt(overlay[i]);
          if (!st) {{ ctx.moveTo(x, y); st = true; }} else ctx.lineTo(x, y);
        }}
        ctx.stroke(); ctx.restore();
      }}

      ctx.save();
      ctx.strokeStyle = lineColor; ctx.lineWidth = 2; ctx.lineJoin = "round";
      ctx.beginPath();
      let st = false, fx = null, lx = null;
      for (let i = 0; i < n; i++) {{
        if (values[i] === null || values[i] === undefined) continue;
        const x = xAt(i), y = yAt(values[i]);
        if (!st) {{ ctx.moveTo(x, y); fx = x; st = true; }} else ctx.lineTo(x, y);
        lx = x;
      }}
      ctx.stroke();
      if (fx !== null && lx !== null && !fearGreedBands) {{
        ctx.lineTo(lx, pad.top + plotH); ctx.lineTo(fx, pad.top + plotH); ctx.closePath();
        ctx.globalAlpha = 0.09; ctx.fillStyle = lineColor; ctx.fill();
      }}
      ctx.restore();

      const ai = hoverIdx !== null ? Math.min(n - 1, Math.max(0, hoverIdx)) : n - 1;
      const hx = xAt(ai);
      if (hoverIdx !== null) {{
        ctx.save(); ctx.strokeStyle = fgCol; ctx.globalAlpha = 0.35; ctx.setLineDash([3, 3]);
        ctx.beginPath(); ctx.moveTo(hx, pad.top); ctx.lineTo(hx, pad.top + plotH); ctx.stroke();
        ctx.restore();
      }}
      if (values[ai] !== null && values[ai] !== undefined) {{
        ctx.beginPath(); ctx.arc(hx, yAt(values[ai]), hoverIdx !== null ? 4.5 : 3.5, 0, Math.PI * 2);
        ctx.fillStyle = lineColor; ctx.fill();
        ctx.lineWidth = 2; ctx.strokeStyle = cssVar("--card"); ctx.stroke();
      }}
      canvas._plotMeta = {{ padLeft: pad.left, plotW, n }};
    }}

    function renderAll() {{
      const total = DATA.dates.length;
      const start = Math.max(0, total - activeRange);
      const dates = DATA.dates.slice(start);
      const idx = hoverIdx !== null ? Math.min(dates.length - 1, Math.max(0, hoverIdx)) : dates.length - 1;
      document.getElementById("hover-date-pill").textContent = dates[idx];

      const comp = DATA.series.composite.slice(start);
      const validComp = comp.filter((v) => v !== null);
      document.getElementById("readout-composite").textContent = `${{fmt(comp[idx], 1, "")}} / 100`;
      document.getElementById("stats-composite").textContent =
        `Low ${{Math.min(...validComp).toFixed(1)}} · High ${{Math.max(...validComp).toFixed(1)}}`;
      drawChart(document.getElementById("canvas-composite"), {{
        dates, values: comp, fixedMin: 0, fixedMax: 100,
        lineColor: cssVar("--primary"), fearGreedBands: true, decimals: 1,
      }});

      for (const ind of INDICATORS) {{
        const vals = DATA.series[ind.id].slice(start);
        const ov = ind.overlayId ? DATA.series[ind.overlayId].slice(start) : null;
        const valid = vals.filter((v) => v !== null);
        let text = fmt(vals[idx], ind.decimals, ind.unit);
        if (ov && ov[idx] !== null && ov[idx] !== undefined) {{
          text += ` (${{ind.overlayLabel}}: ${{fmt(ov[idx], ind.decimals, ind.unit)}})`;
        }}
        document.getElementById("readout-" + ind.id).textContent = text;
        document.getElementById("stats-" + ind.id).textContent =
          `L: ${{fmt(Math.min(...valid), ind.decimals, ind.unit)}} · H: ${{fmt(Math.max(...valid), ind.decimals, ind.unit)}}`;
        drawChart(document.getElementById("canvas-" + ind.id), {{
          dates, values: vals, overlay: ov, lineColor: ind.color,
          zeroLine: ind.zeroLine, decimals: ind.decimals,
        }});
      }}
    }}

    function bindHover(canvas) {{
      function move(clientX) {{
        const m = canvas._plotMeta;
        if (!m) return;
        const rel = Math.max(0, Math.min(1, (clientX - canvas.getBoundingClientRect().left - m.padLeft) / m.plotW));
        const next = Math.round(rel * (m.n - 1));
        if (next !== hoverIdx) {{ hoverIdx = next; renderAll(); }}
      }}
      canvas.addEventListener("mousemove", (e) => move(e.clientX));
      canvas.addEventListener("mouseleave", () => {{ hoverIdx = null; renderAll(); }});
    }}

    const hScore = DATA.headline.score !== undefined ? `${{DATA.headline.score}} / 100 · ` : "";
    styleBadge(document.getElementById("headline-badge"), hScore + titleCase(DATA.headline.rating), DATA.headline.rating);
    buildCards();
    bindHover(document.getElementById("canvas-composite"));
    INDICATORS.forEach((ind) => bindHover(document.getElementById("canvas-" + ind.id)));

    document.querySelectorAll(".range-btn").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        activeRange = Number(btn.dataset.range);
        hoverIdx = null;
        document.querySelectorAll(".range-btn").forEach((b) => b.classList.toggle("active", b === btn));
        renderAll();
      }});
    }});

    document.getElementById("theme-toggle").addEventListener("click", () => {{
      const root = document.documentElement;
      root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
      renderAll();
    }});

    new ResizeObserver(() => renderAll()).observe(document.body);
    requestAnimationFrame(renderAll);
  </script>
</body>
</html>
"""


def generate_plots(
    months: int = 12,
    output_dir: Path | None = None,
    fear_threshold: float = 25.0,
    greed_threshold: float = 75.0,
    open_browser: bool = False,
    dataset: HistoricalDataset | None = None,
) -> PlotArtifacts:
    """Fetch historical indicator series and write interactive HTML + static SVG plots."""
    data = dataset or fetch_fear_greed_history(months=months)
    out_dir = output_dir or (PROJECT_ROOT / "plots")
    out_dir.mkdir(parents=True, exist_ok=True)

    stem = f"fear_greed_{months}m"
    html_path = out_dir / f"{stem}.html"
    svg_path = out_dir / f"{stem}.svg"

    html_path.write_text(
        render_html_dashboard(data, fear_threshold=fear_threshold, greed_threshold=greed_threshold),
        encoding="utf-8",
    )
    svg_path.write_text(
        render_svg_dashboard(data, fear_threshold=fear_threshold, greed_threshold=greed_threshold),
        encoding="utf-8",
    )

    if open_browser:
        webbrowser.open(html_path.resolve().as_uri())

    return PlotArtifacts(
        html_path=html_path,
        svg_path=svg_path,
        start_date=data.start_date,
        end_date=data.end_date,
        trading_days=len(data.dates),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Plot the Fear & Greed Index and all 7 underlying indicators."
    )
    parser.add_argument(
        "--months",
        type=int,
        default=12,
        help="Number of months of history to plot (default: 12).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Directory to write generated plot files (default: ./plots).",
    )
    parser.add_argument(
        "--open",
        dest="open_browser",
        action="store_true",
        help="Open the generated interactive HTML dashboard in your default browser.",
    )
    args = parser.parse_args(argv)
    artifacts = generate_plots(
        months=args.months,
        output_dir=args.out_dir,
        open_browser=args.open_browser,
    )
    print(
        f"Generated {args.months}-month plots ({artifacts.start_date} to {artifacts.end_date}, "
        f"{artifacts.trading_days} trading days):"
    )
    print(f"  Interactive HTML: {artifacts.html_path}")
    print(f"  Vector SVG:       {artifacts.svg_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
