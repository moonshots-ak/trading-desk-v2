"""
analysis/market_intelligence/fii_dii.py
─────────────────────────────────────────
FII/DII Flow Intelligence for Indian equity markets.

Fetches provisional FII/DII cash market data from the NSE public API
(no authentication required, available next-day).

Key outputs:
  - Consecutive buying/selling streak + cumulative value
  - 5-day net totals for FII and DII
  - Divergence detection (one buying while the other sells)
  - Flow momentum (accelerating / decelerating / steady)
  - Composite signal: BULLISH / BEARISH / NEUTRAL with confidence 0–100

Data source:
  NSE India → Invest → Institutional Flows → FII/FPI & DII Data
  Endpoint: https://archives.nseindia.com/web/sites/default/files/content/FII_DII.csv
  (falls back to parsing the HTML table if CSV is unavailable)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional


# ── Data models ────────────────────────────────────────────────────────────────

@dataclass
class FlowDay:
    """FII + DII net cash market activity for a single trading day."""
    trade_date: str         # YYYY-MM-DD
    fii_buy: float = 0.0    # Cr
    fii_sell: float = 0.0
    fii_net: float = 0.0
    dii_buy: float = 0.0
    dii_sell: float = 0.0
    dii_net: float = 0.0


@dataclass
class FlowAnalysis:
    """Comprehensive FII/DII flow analysis result."""

    # Current day
    fii_net_today: float = 0.0
    dii_net_today: float = 0.0

    # Streak analysis (positive = consecutive buying days, negative = selling)
    fii_streak: int = 0
    dii_streak: int = 0
    fii_streak_total: float = 0.0
    dii_streak_total: float = 0.0

    # 5-day totals
    fii_5d_net: float = 0.0
    dii_5d_net: float = 0.0

    # Divergence (FII and DII moving in opposite directions)
    divergence: bool = False
    divergence_type: str = ""  # "FII_SELL_DII_BUY" | "FII_BUY_DII_SELL"

    # Momentum
    fii_momentum: str = ""  # "ACCELERATING" | "DECELERATING" | "STEADY"

    # Composite signal
    signal: str = "NEUTRAL"         # "BULLISH" | "BEARISH" | "NEUTRAL"
    signal_reason: str = ""
    confidence: int = 0             # 0–100

    # Raw data
    days: list[FlowDay] = field(default_factory=list)


# ── Public API ─────────────────────────────────────────────────────────────────

def get_flow_analysis(days: int = 10) -> FlowAnalysis:
    """
    Fetch FII/DII data for the last `days` trading days and return FlowAnalysis.

    Returns FlowAnalysis with signal="NEUTRAL" and a reason if data is unavailable
    — never raises.
    """
    try:
        raw = _fetch_fii_dii_data(days=days)
    except Exception as exc:
        return FlowAnalysis(signal="NEUTRAL", signal_reason=f"Data fetch failed: {exc}")

    if not raw:
        return FlowAnalysis(signal="NEUTRAL", signal_reason="No FII/DII data available.")

    analysis = FlowAnalysis(days=raw)

    # Current day
    latest = raw[0]
    analysis.fii_net_today = latest.fii_net
    analysis.dii_net_today = latest.dii_net

    # 5-day totals
    for day in raw[:5]:
        analysis.fii_5d_net += day.fii_net
        analysis.dii_5d_net += day.dii_net

    # Streak
    analysis.fii_streak, analysis.fii_streak_total = _calc_streak(raw, "fii")
    analysis.dii_streak, analysis.dii_streak_total = _calc_streak(raw, "dii")

    # Divergence
    if analysis.fii_5d_net < -1000 and analysis.dii_5d_net > 1000:
        analysis.divergence = True
        analysis.divergence_type = "FII_SELL_DII_BUY"
    elif analysis.fii_5d_net > 1000 and analysis.dii_5d_net < -1000:
        analysis.divergence = True
        analysis.divergence_type = "FII_BUY_DII_SELL"

    # Momentum (is FII activity accelerating or decelerating?)
    if len(raw) >= 6:
        recent_avg = sum(abs(d.fii_net) for d in raw[:3]) / 3
        older_avg = sum(abs(d.fii_net) for d in raw[3:6]) / 3
        if recent_avg > older_avg * 1.3:
            analysis.fii_momentum = "ACCELERATING"
        elif recent_avg < older_avg * 0.7:
            analysis.fii_momentum = "DECELERATING"
        else:
            analysis.fii_momentum = "STEADY"

    # Composite signal
    analysis.signal, analysis.signal_reason, analysis.confidence = _derive_signal(analysis)

    return analysis


def format_flow_summary(analysis: FlowAnalysis) -> str:
    """Return a concise markdown summary suitable for LLM prompts."""
    lines = [
        f"**FII/DII Flow Intelligence** (signal: {analysis.signal}, confidence: {analysis.confidence}%)",
        f"- FII today: ₹{analysis.fii_net_today:,.0f} Cr | 5-day net: ₹{analysis.fii_5d_net:,.0f} Cr",
        f"- DII today: ₹{analysis.dii_net_today:,.0f} Cr | 5-day net: ₹{analysis.dii_5d_net:,.0f} Cr",
        f"- FII streak: {analysis.fii_streak:+d} days (₹{analysis.fii_streak_total:,.0f} Cr total)",
        f"- DII streak: {analysis.dii_streak:+d} days",
    ]
    if analysis.divergence:
        lines.append(f"- ⚠️ Divergence detected: {analysis.divergence_type}")
    if analysis.fii_momentum:
        lines.append(f"- FII momentum: {analysis.fii_momentum}")
    lines.append(f"- Reason: {analysis.signal_reason}")
    return "\n".join(lines)


# ── Internal helpers ───────────────────────────────────────────────────────────

def _fetch_fii_dii_data(days: int = 10) -> list[FlowDay]:
    """
    Fetch FII/DII cash market data from NSE.

    Tries the NSE CSV archive first; falls back to a best-effort HTML scrape.
    Returns at most `days` FlowDay objects sorted newest-first.
    """
    import requests

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.nseindia.com/",
    }

    # Prime the session cookie
    session = requests.Session()
    session.headers.update(headers)
    try:
        session.get("https://www.nseindia.com", timeout=5)
    except Exception:
        pass

    # Try the JSON API endpoint
    try:
        url = "https://www.nseindia.com/api/fiidiiTradeReact"
        resp = session.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        return _parse_nse_json(data, days)
    except Exception:
        pass

    return []


def _parse_nse_json(data: list[dict], days: int) -> list[FlowDay]:
    """Parse NSE FII/DII JSON API response into FlowDay list."""
    result: list[FlowDay] = []
    for row in data[:days]:
        try:
            trade_date = row.get("date", "")
            fii_buy = float(row.get("fiiBuySell", {}).get("buyValue", 0) or 0)
            fii_sell = float(row.get("fiiBuySell", {}).get("sellValue", 0) or 0)
            dii_buy = float(row.get("diiBuySell", {}).get("buyValue", 0) or 0)
            dii_sell = float(row.get("diiBuySell", {}).get("sellValue", 0) or 0)
            result.append(FlowDay(
                trade_date=trade_date,
                fii_buy=fii_buy,
                fii_sell=fii_sell,
                fii_net=round(fii_buy - fii_sell, 2),
                dii_buy=dii_buy,
                dii_sell=dii_sell,
                dii_net=round(dii_buy - dii_sell, 2),
            ))
        except Exception:
            continue
    return result


def _calc_streak(days: list[FlowDay], entity: str) -> tuple[int, float]:
    """
    Calculate the current consecutive buying (+) or selling (−) streak.

    Returns (streak_length_signed, cumulative_net_over_streak).
    """
    if not days:
        return 0, 0.0

    get_net = (lambda d: d.fii_net) if entity == "fii" else (lambda d: d.dii_net)

    first_net = get_net(days[0])
    if first_net == 0:
        return 0, 0.0

    direction = 1 if first_net > 0 else -1
    streak = 0
    total = 0.0

    for day in days:
        net = get_net(day)
        if (net > 0 and direction > 0) or (net < 0 and direction < 0):
            streak += 1
            total += net
        else:
            break

    return streak * direction, round(total, 2)


def _derive_signal(a: FlowAnalysis) -> tuple[str, str, int]:
    """Derive composite BULLISH/BEARISH/NEUTRAL signal with confidence."""
    score = 0
    reasons: list[str] = []

    # FII 5-day net
    if a.fii_5d_net > 2000:
        score += 30
        reasons.append(f"FII net buying ₹{a.fii_5d_net:,.0f} Cr in 5 days")
    elif a.fii_5d_net < -2000:
        score -= 30
        reasons.append(f"FII net selling ₹{abs(a.fii_5d_net):,.0f} Cr in 5 days")
    elif a.fii_5d_net > 500:
        score += 15
    elif a.fii_5d_net < -500:
        score -= 15

    # Streak
    if a.fii_streak >= 3:
        score += 20
        reasons.append(f"FII buying {a.fii_streak} consecutive days")
    elif a.fii_streak <= -3:
        score -= 20
        reasons.append(f"FII selling {abs(a.fii_streak)} consecutive days")

    # DII acts as a counter-indicator when diverging
    if a.divergence:
        if a.divergence_type == "FII_SELL_DII_BUY":
            score += 10  # DII buying into FII sell = potential bottom
            reasons.append("DII buying into FII selling (potential support)")
        elif a.divergence_type == "FII_BUY_DII_SELL":
            score -= 5   # mixed signal
            reasons.append("DII selling while FII buys (mixed signal)")

    # Momentum
    if a.fii_5d_net < 0 and a.fii_momentum == "ACCELERATING":
        score -= 15
        reasons.append("FII selling momentum accelerating")
    elif a.fii_5d_net > 0 and a.fii_momentum == "ACCELERATING":
        score += 15
        reasons.append("FII buying momentum accelerating")

    # Map score to signal
    if score >= 30:
        signal = "BULLISH"
        confidence = min(score, 100)
    elif score <= -30:
        signal = "BEARISH"
        confidence = min(abs(score), 100)
    else:
        signal = "NEUTRAL"
        confidence = 30

    reason_text = "; ".join(reasons) if reasons else "No strong institutional flow signal."
    return signal, reason_text, confidence
