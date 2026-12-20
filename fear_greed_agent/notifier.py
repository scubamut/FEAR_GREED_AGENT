"""Email formatter and SMTP sender for Fear & Greed alerts."""

from __future__ import annotations

import html
import smtplib
from email.message import EmailMessage

from fear_greed_agent.analyzer import AnalysisResult
from fear_greed_agent.config import Settings
from fear_greed_agent.indicators import FearGreedReport


def _zone_colors(zone: str) -> tuple[str, str]:
    """Return (badge_bg, badge_fg) hex colors for a sentiment zone."""
    palette = {
        "extreme_fear": ("#B91C1C", "#FFFFFF"),
        "fear": ("#EA580C", "#FFFFFF"),
        "neutral": ("#475569", "#FFFFFF"),
        "greed": ("#15803D", "#FFFFFF"),
        "extreme_greed": ("#065F46", "#FFFFFF"),
    }
    return palette.get(zone, ("#334155", "#FFFFFF"))


def _indicator_bar_color(score: float) -> str:
    if score < 25:
        return "#DC2626"
    if score < 45:
        return "#F97316"
    if score <= 55:
        return "#64748B"
    if score <= 75:
        return "#16A34A"
    return "#047857"


def build_email_subject(report: FearGreedReport) -> str:
    score = report.cnn_headline_score if report.cnn_headline_score is not None else report.compiled_score
    prefix = "[ALERT] " if report.zone in {"extreme_fear", "extreme_greed"} else ""
    return f"{prefix}Fear & Greed Index: {score:.1f}/100 ({report.rating})"


def build_plain_text_body(
    report: FearGreedReport,
    analysis: AnalysisResult,
    trigger_reason: str,
) -> str:
    score = report.cnn_headline_score if report.cnn_headline_score is not None else report.compiled_score
    lines = [
        f"US MARKET FEAR & GREED ALERT: {score:.1f}/100 ({report.rating})",
        f"7-Indicator Equal-Weighted Average: {report.compiled_score:.1f}/100",
        f"Trigger: {trigger_reason}",
        f"Checked At (UTC): {report.fetched_at}",
        "",
        "HISTORICAL COMPARISON",
        f"  Previous Close: {report.previous_close if report.previous_close is not None else 'N/A'}",
        f"  1 Week Ago:     {report.previous_1_week if report.previous_1_week is not None else 'N/A'}",
        f"  1 Month Ago:    {report.previous_1_month if report.previous_1_month is not None else 'N/A'}",
        f"  1 Year Ago:     {report.previous_1_year if report.previous_1_year is not None else 'N/A'}",
        "",
        "7-INDICATOR BREAKDOWN",
    ]
    for idx, ind in enumerate(report.indicators, start=1):
        raw_str = f" | raw: {ind.raw_value}" if ind.raw_value is not None else ""
        ref_str = f" (ref: {ind.reference_value})" if ind.reference_value is not None else ""
        lines.append(f"  {idx}. {ind.name}: {ind.score:.1f}/100 [{ind.rating}]{raw_str}{ref_str}")

    ai_label = f"GEMINI ANALYSIS ({analysis.model})" if analysis.used_gemini else "SUMMARY"
    lines.extend(["", ai_label, analysis.text])
    return "\n".join(lines)


def build_html_body(
    report: FearGreedReport,
    analysis: AnalysisResult,
    trigger_reason: str,
) -> str:
    score = report.cnn_headline_score if report.cnn_headline_score is not None else report.compiled_score
    badge_bg, badge_fg = _zone_colors(report.zone)

    rows_html = []
    for ind in report.indicators:
        bar_color = _indicator_bar_color(ind.score)
        bar_width = max(0, min(100, int(round(ind.score))))
        raw_display = f"{ind.raw_value}" if ind.raw_value is not None else "—"
        if ind.reference_value is not None:
            raw_display = f"{raw_display} (MA: {ind.reference_value})"

        rows_html.append(
            f"""
            <tr>
              <td style="padding:10px 8px;border-bottom:1px solid #E2E8F0;">
                <div style="font-weight:600;color:#0F172A;">{html.escape(ind.name)}</div>
                <div style="font-size:12px;color:#64748B;">{html.escape(ind.description)}</div>
              </td>
              <td style="padding:10px 8px;border-bottom:1px solid #E2E8F0;white-space:nowrap;width:130px;">
                <div style="font-weight:700;color:{bar_color};">{ind.score:.1f} / 100</div>
                <div style="background:#E2E8F0;border-radius:4px;height:6px;width:110px;margin-top:4px;">
                  <div style="background:{bar_color};height:6px;border-radius:4px;width:{bar_width}%;"></div>
                </div>
              </td>
              <td style="padding:10px 8px;border-bottom:1px solid #E2E8F0;font-weight:600;color:{bar_color};white-space:nowrap;">
                {html.escape(ind.rating)}
              </td>
              <td style="padding:10px 8px;border-bottom:1px solid #E2E8F0;color:#334155;font-size:13px;white-space:nowrap;">
                {html.escape(raw_display)}
              </td>
            </tr>
            """
        )

    def _fmt(val: float | None) -> str:
        return f"{val:.1f}" if val is not None else "—"

    analysis_html = html.escape(analysis.text).replace("\n", "<br>")
    ai_heading = (
        f"Gemini AI Synthesis ({html.escape(analysis.model or '')})"
        if analysis.used_gemini
        else "Sentiment Summary"
    )

    return f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:24px;background:#F8FAFC;font-family:Segoe UI,Arial,sans-serif;color:#0F172A;">
  <div style="max-width:700px;margin:0 auto;background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;overflow:hidden;">
    <div style="padding:24px;background:#0F172A;color:#FFFFFF;">
      <div style="font-size:12px;letter-spacing:0.08em;text-transform:uppercase;color:#94A3B8;">
        7-Indicator US Stock Market Monitor
      </div>
      <div style="margin-top:8px;display:flex;align-items:center;gap:12px;">
        <span style="font-size:34px;font-weight:800;">{score:.1f}</span>
        <span style="display:inline-block;padding:6px 12px;border-radius:999px;background:{badge_bg};color:{badge_fg};font-weight:700;font-size:14px;">
          {html.escape(report.rating)}
        </span>
      </div>
      <div style="margin-top:10px;font-size:13px;color:#CBD5E1;">
        {html.escape(trigger_reason)}
      </div>
      <div style="margin-top:6px;font-size:12px;color:#94A3B8;">
        7-Indicator Equal-Weighted Avg: {report.compiled_score:.1f} &bull; Checked (UTC): {html.escape(report.fetched_at)}
      </div>
    </div>

    <div style="padding:16px 24px;background:#F1F5F9;border-bottom:1px solid #E2E8F0;font-size:13px;color:#334155;">
      <strong>Prev Close:</strong> {_fmt(report.previous_close)} &nbsp;|&nbsp;
      <strong>1W Ago:</strong> {_fmt(report.previous_1_week)} &nbsp;|&nbsp;
      <strong>1M Ago:</strong> {_fmt(report.previous_1_month)} &nbsp;|&nbsp;
      <strong>1Y Ago:</strong> {_fmt(report.previous_1_year)}
    </div>

    <div style="padding:20px 24px;">
      <h3 style="margin:0 0 10px 0;font-size:16px;color:#0F172A;">{ai_heading}</h3>
      <div style="padding:14px 16px;background:#F8FAFC;border-left:4px solid {badge_bg};border-radius:6px;font-size:14px;line-height:1.55;color:#1E293B;">
        {analysis_html}
      </div>

      <h3 style="margin:24px 0 10px 0;font-size:16px;color:#0F172A;">7 Underlying Indicators</h3>
      <table style="width:100%;border-collapse:collapse;font-size:14px;">
        <thead>
          <tr style="text-align:left;background:#F8FAFC;color:#475569;font-size:12px;text-transform:uppercase;">
            <th style="padding:8px;border-bottom:2px solid #E2E8F0;">Indicator</th>
            <th style="padding:8px;border-bottom:2px solid #E2E8F0;">Score</th>
            <th style="padding:8px;border-bottom:2px solid #E2E8F0;">Rating</th>
            <th style="padding:8px;border-bottom:2px solid #E2E8F0;">Latest Value</th>
          </tr>
        </thead>
        <tbody>
          {"".join(rows_html)}
        </tbody>
      </table>
    </div>
  </div>
</body>
</html>
"""


def send_alert_email(
    report: FearGreedReport,
    analysis: AnalysisResult,
    trigger_reason: str,
    settings: Settings,
) -> None:
    """Send an HTML + plain-text alert email via SMTP."""
    if not settings.email_configured:
        raise RuntimeError(
            "Email settings are incomplete. Set SMTP_HOST, SMTP_PORT, SMTP_USER, "
            "SMTP_PASSWORD, EMAIL_FROM, and EMAIL_TO in your .env file."
        )

    msg = EmailMessage()
    msg["Subject"] = build_email_subject(report)
    msg["From"] = settings.email_from
    msg["To"] = ", ".join(settings.email_to)
    msg.set_content(build_plain_text_body(report, analysis, trigger_reason))
    msg.add_alternative(build_html_body(report, analysis, trigger_reason), subtype="html")

    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20) as server:
            server.login(settings.smtp_user or "", settings.smtp_password or "")
            server.send_message(msg)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(settings.smtp_user or "", settings.smtp_password or "")
            server.send_message(msg)
