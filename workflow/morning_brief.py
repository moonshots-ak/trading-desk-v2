"""
workflow/morning_brief.py
──────────────────────────
Pre-market Morning Brief package.

Assembles a daily pre-market context report with:
  1. Market snapshot (NIFTY50, BANKNIFTY, India VIX) via yfinance
  2. FII/DII institutional flow intelligence
  3. Key technical levels (support/resistance, 200-DMA) for major indices
  4. Upcoming events (F&O expiry, scheduled earnings)
  5. Trade agenda — actionable summary based on flows + levels

Designed to be called once before market open (by schedule or dashboard button).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

import structlog

logger = structlog.get_logger(__name__)


async def generate_morning_brief() -> dict[str, Any]:
    """
    Generate the morning brief package.

    Returns a dict with keys:
      market_snapshot, fii_dii, key_levels, upcoming_events, agenda, generated_at
    """
    generated_at = datetime.now(timezone.utc).isoformat()
    result: dict[str, Any] = {"generated_at": generated_at}

    # ── 1. Market snapshot ─────────────────────────────────────────────────────
    result["market_snapshot"] = _get_market_snapshot()

    # ── 2. FII/DII flows ──────────────────────────────────────────────────────
    try:
        from analysis.market_intelligence.fii_dii import get_flow_analysis
        flow = get_flow_analysis(days=10)
        result["fii_dii"] = {
            "signal": flow.signal,
            "signal_reason": flow.signal_reason,
            "confidence": flow.confidence,
            "fii_net_today": flow.fii_net_today,
            "dii_net_today": flow.dii_net_today,
            "fii_5d_net": flow.fii_5d_net,
            "dii_5d_net": flow.dii_5d_net,
            "fii_streak": flow.fii_streak,
            "dii_streak": flow.dii_streak,
            "divergence": flow.divergence,
            "divergence_type": flow.divergence_type,
            "fii_momentum": flow.fii_momentum,
            "days": [
                {
                    "trade_date": d.trade_date,
                    "fii_net": d.fii_net,
                    "dii_net": d.dii_net,
                    "fii_buy": d.fii_buy,
                    "fii_sell": d.fii_sell,
                    "dii_buy": d.dii_buy,
                    "dii_sell": d.dii_sell,
                }
                for d in flow.days[:7]
            ],
        }
    except Exception as exc:
        logger.warning("morning_brief.fii_dii_error", error=str(exc))
        result["fii_dii"] = {"signal": "NEUTRAL", "signal_reason": "Data unavailable"}

    # ── 3. Key technical levels ────────────────────────────────────────────────
    result["key_levels"] = _get_key_levels()

    # ── 4. Upcoming events ─────────────────────────────────────────────────────
    result["upcoming_events"] = _get_upcoming_events()

    # ── 5. Trade agenda ────────────────────────────────────────────────────────
    result["agenda"] = _build_agenda(result)

    return result


# ── Helpers ────────────────────────────────────────────────────────────────────

def _get_market_snapshot() -> dict[str, Any]:
    """Fetch NIFTY50, BANKNIFTY, India VIX snapshot via yfinance."""
    indices = {
        "NIFTY50": "^NSEI",
        "BANKNIFTY": "^NSEBANK",
        "India VIX": "^NSEINDVIX",
    }
    snapshot: dict[str, Any] = {}
    try:
        import yfinance as yf
        for name, ticker_sym in indices.items():
            try:
                t = yf.Ticker(ticker_sym)
                info = t.fast_info
                last = getattr(info, "last_price", None)
                prev = getattr(info, "previous_close", None)
                if last and prev:
                    change_pct = (last - prev) / prev * 100
                else:
                    change_pct = 0.0
                snapshot[name] = {
                    "last": round(last, 2) if last else 0.0,
                    "change_pct": round(change_pct, 2),
                    "prev_close": round(prev, 2) if prev else 0.0,
                }
            except Exception:
                snapshot[name] = {"last": 0.0, "change_pct": 0.0, "prev_close": 0.0}
    except Exception:
        pass
    return snapshot


def _get_key_levels() -> dict[str, Any]:
    """Compute key technical levels (200-DMA, 52-week H/L) for NIFTY50."""
    levels: dict[str, Any] = {}
    try:
        import yfinance as yf
        import pandas as pd
        t = yf.Ticker("^NSEI")
        df = t.history(period="1y", interval="1d", auto_adjust=True)
        if not df.empty:
            close = df["Close"]
            levels["nifty_200dma"] = round(float(close.rolling(200).mean().iloc[-1]), 2)
            levels["nifty_50dma"] = round(float(close.rolling(50).mean().iloc[-1]), 2)
            levels["nifty_52w_high"] = round(float(close.max()), 2)
            levels["nifty_52w_low"] = round(float(close.min()), 2)
            levels["nifty_current"] = round(float(close.iloc[-1]), 2)
    except Exception:
        pass
    return levels


def _get_upcoming_events() -> list[dict[str, str]]:
    """
    Return a list of upcoming calendar events (F&O expiry, holidays).

    F&O expiry = last Thursday of the month. Returns next 2 expiry dates.
    """
    events: list[dict[str, str]] = []
    today = date.today()

    # Next two F&O expiry Thursdays (last Thursday of the month)
    for delta_months in range(3):
        target_month = (today.month + delta_months - 1) % 12 + 1
        target_year = today.year + (today.month + delta_months - 1) // 12
        # Find last Thursday
        last_day = date(target_year, target_month, 28)
        while last_day.month == target_month:
            last_day = last_day.replace(day=last_day.day + 1) if last_day.day < 31 else last_day
            break
        # Last Thursday = find Thursday on or before last day of month
        from calendar import monthrange
        _, month_days = monthrange(target_year, target_month)
        last_thursday = date(target_year, target_month, month_days)
        while last_thursday.weekday() != 3:  # 3 = Thursday
            last_thursday -= timedelta(days=1)
        if last_thursday >= today:
            events.append({
                "date": last_thursday.isoformat(),
                "event": f"F&O Monthly Expiry ({last_thursday.strftime('%b %Y')})",
            })
        if len(events) >= 2:
            break

    return events


def _build_agenda(result: dict[str, Any]) -> str:
    """Build a plain-text actionable agenda from the brief data."""
    lines: list[str] = []
    fii = result.get("fii_dii", {})
    snap = result.get("market_snapshot", {})
    levels = result.get("key_levels", {})

    fii_signal = fii.get("signal", "NEUTRAL")
    nifty = snap.get("NIFTY50", {}).get("last", 0)
    nifty_200dma = levels.get("nifty_200dma", 0)

    # Market posture
    if fii_signal == "BULLISH":
        lines.append("✅ **Bias: BULLISH** — FII flows support the long side.")
    elif fii_signal == "BEARISH":
        lines.append("⛔ **Bias: BEARISH** — FII outflows; prefer hedged or cash positions.")
    else:
        lines.append("➡️ **Bias: NEUTRAL** — No strong institutional signal; trade setups on merit.")

    # Price vs 200-DMA
    if nifty and nifty_200dma:
        if nifty > nifty_200dma:
            lines.append(f"📈 NIFTY ({nifty:,.0f}) is **above** 200-DMA ({nifty_200dma:,.0f}) — primary trend bullish.")
        else:
            lines.append(f"📉 NIFTY ({nifty:,.0f}) is **below** 200-DMA ({nifty_200dma:,.0f}) — caution on longs.")

    # Divergence warning
    if fii.get("divergence"):
        lines.append(f"⚠️ FII/DII divergence: {fii.get('divergence_type', '')} — watch for trend reversal.")

    # Expiry check
    events = result.get("upcoming_events", [])
    if events:
        next_expiry = events[0]
        days_to_expiry = (date.fromisoformat(next_expiry["date"]) - date.today()).days
        if days_to_expiry <= 3:
            lines.append(f"📅 **F&O expiry in {days_to_expiry} day(s)** — avoid holding naked positions overnight.")

    if not lines:
        lines.append("No specific trade agenda. Monitor key levels and manage open positions.")

    return "\n".join(lines)
