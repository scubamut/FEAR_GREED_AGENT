# US Market Fear & Greed 7-Indicator Alert Agent

A standalone Python agent that compiles the 7 classic US stock market Fear & Greed indicators, synthesizes market sentiment with **Gemini**, and emails you when sentiment enters **Extreme Fear (`< 25`)** or **Extreme Greed (`> 75`)**.

## The 7 Tracked Indicators
1. **Market Momentum** — S&P 500 vs. its 125-day moving average
2. **Stock Price Strength** — NYSE net new 52-week highs vs. 52-week lows
3. **Stock Price Breadth** — McClellan Volume Summation Index
4. **Put and Call Options** — 5-day average CBOE equity put/call ratio
5. **Market Volatility** — CBOE VIX vs. its 50-day moving average
6. **Safe Haven Demand** — 20-day stock vs. Treasury bond return difference
7. **Junk Bond Demand** — High-yield vs. investment-grade bond yield spread

## Configuration

Copy the settings from `.env.example` into your `.env` file and fill in your SMTP details:

```env
GEMINI_MODEL=gemini-2.5-flash
FEAR_THRESHOLD=25
GREED_THRESHOLD=75
ALERT_MODE=on_enter
EXTREME_DRIFT_REALERT=5

SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your_16_char_gmail_app_password
EMAIL_FROM=your_email@gmail.com
EMAIL_TO=your_email@gmail.com
```

> **Gmail tip:** Enable 2-Step Verification on your Google Account and generate a 16-character **App Password** at https://myaccount.google.com/apppasswords to use as `SMTP_PASSWORD` (do not use your regular Google password).

`GEMINI_API_KEY` is automatically read from your Windows User environment variable (or `.env` if set there).

## Running Manually

```powershell
# Preview live 7-indicator compilation + Gemini synthesis (no email sent)
.\run_agent.bat --dry-run

# Test email delivery right now (even if the market is Neutral)
.\run_agent.bat --force-email

# Standard run (sends email only when alert conditions trigger)
.\run_agent.bat

# Machine-readable JSON output
.\run_agent.bat --json

# Generate 12-month interactive HTML + SVG plots into .\plots\ and open in browser
.\plot_indicators.bat

# Generate custom-range plots via run_agent.bat (e.g., 6 months)
.\run_agent.bat --plot --months 6 --open-plot
```

## Plotting the 7 Indicators

- **`.\plot_indicators.bat`** fetches 12 months of daily history from CNN's Fear & Greed feed, writes both an offline interactive HTML dashboard (`plots\fear_greed_12m.html`) and a static vector SVG (`plots\fear_greed_12m.svg`), and opens the interactive dashboard in your browser.
- Pass `--months 6` (or `3`, `12`, etc.) to customize the lookback window, or run `.\run_agent.bat --plot` to generate files without launching a browser window.

## Scheduling Daily Runs (Windows Task Scheduler)

Register a daily scheduled task (default **4:30 PM**, right after US market close at 4:00 PM ET—adjust `-Time` for your local timezone):

```powershell
powershell -ExecutionPolicy Bypass -File .\setup_task_scheduler.ps1 -Time "16:30"
```

To test the scheduled task right away:
```powershell
Start-ScheduledTask -TaskName "FearGreedDailyAlertAgent"
```

To remove it later:
```powershell
powershell -ExecutionPolicy Bypass -File .\setup_task_scheduler.ps1 -Uninstall
```
