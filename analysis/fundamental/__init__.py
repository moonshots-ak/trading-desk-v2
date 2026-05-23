from __future__ import annotations

import json
from typing import Any

import structlog

logger = structlog.get_logger(__name__)


async def summarize_fundamentals(symbol: str, data: dict[str, Any]) -> str:
    """
    Generate an LLM-based fundamental analysis summary for a symbol.
    """
    from llm import complete
    from llm.prompts import FUNDAMENTAL_ANALYSIS_SYSTEM

    prompt = (
        f"Provide a concise fundamental analysis of {symbol} based on the following data.\n"
        f"Cover: valuation (P/E, P/B), profitability (ROE, margins), leverage, and growth outlook.\n"
        f"Be objective. Max 4 sentences.\n\n"
        f"Data:\n{json.dumps(data, indent=2, default=str)}"
    )

    try:
        return await complete(prompt=prompt, system=FUNDAMENTAL_ANALYSIS_SYSTEM)
    except Exception as exc:
        logger.warning("fundamental.summarize.error", symbol=symbol, error=str(exc))
        return "Fundamental analysis summary unavailable."


def score_fundamentals(data: dict[str, Any]) -> dict[str, Any]:
    """
    Score fundamental metrics and return a simple quality dict.
    Used for collation weighting.
    """
    score = 0
    flags: list[str] = []

    pe = data.get("pe_ratio")
    if pe and 0 < pe < 25:
        score += 2
        flags.append("Reasonable P/E")
    elif pe and pe > 40:
        score -= 1
        flags.append("High P/E — growth stock or overvalued")

    roe = data.get("roe")
    if roe and roe > 0.15:
        score += 2
        flags.append("Strong ROE > 15%")
    elif roe and roe < 0.05:
        score -= 1
        flags.append("Weak ROE < 5%")

    de = data.get("debt_to_equity")
    if de is not None and de < 0.5:
        score += 1
        flags.append("Low debt/equity")
    elif de and de > 2.0:
        score -= 1
        flags.append("High leverage — D/E > 2")

    pb = data.get("pb_ratio")
    if pb and 0 < pb < 3:
        score += 1
        flags.append("Attractive P/B")

    return {
        "score": score,
        "max_score": 6,
        "quality_pct": round(max(score, 0) / 6 * 100, 1),
        "flags": flags,
    }
