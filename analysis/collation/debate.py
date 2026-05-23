"""
analysis/collation/debate.py
──────────────────────────────
Multi-Agent Debate Engine for conviction scoring.

Three agents analyse the same strategy matrix and technical data:
  1. Bull Agent   — builds the strongest possible BUY case
  2. Bear Agent   — builds the strongest possible SELL/SHORT case
  3. Facilitator  — weighs both cases, reaches a final verdict

Each agent is a separate LLM call with a different system persona.
The facilitator's verdict overwrites the simple weighted-score signal
when the debate has sufficient conviction differential.

Usage:
    from analysis.collation.debate import run_debate, DebateResult

    result = await run_debate(symbol, strategy_signals, technical_summary,
                               fundamental_summary, sector_summary, conviction_score)
"""
from __future__ import annotations

from dataclasses import dataclass

import structlog

logger = structlog.get_logger(__name__)

# ── Data model ────────────────────────────────────────────────────────────────

@dataclass
class DebateResult:
    """Output of the multi-agent debate."""
    bull_case: str          # Bull agent's full argument
    bear_case: str          # Bear agent's full argument
    facilitator_verdict: str  # Facilitator's synthesis
    final_signal: str       # BUY | SELL | HOLD | NEUTRAL (overrides weighted score)
    confidence_delta: float  # Facilitator's confidence in the override (0–1)
    debate_summary: str      # Short one-paragraph summary for the full report


# ── System prompts ────────────────────────────────────────────────────────────

_BULL_SYSTEM = """You are the Bull Analyst on a quantitative trading desk focused on Indian equities.
Your job: build the STRONGEST possible BUY case for the given stock using only the data provided.
Ignore your personal biases. You MUST find the most compelling bullish arguments.
Do not hedge. Be direct. Write 3-5 concise bullet points, each starting with "▲".
End with: BULL_SIGNAL: BUY (if you see genuine opportunity) or BULL_SIGNAL: NEUTRAL (if evidence is genuinely weak)."""

_BEAR_SYSTEM = """You are the Bear Analyst on a quantitative trading desk focused on Indian equities.
Your job: build the STRONGEST possible SELL/SHORT case for the given stock using only the data provided.
Ignore your personal biases. You MUST find the most compelling bearish arguments and risks.
Do not hedge. Be direct. Write 3-5 concise bullet points, each starting with "▼".
End with: BEAR_SIGNAL: SELL (if you see genuine risk) or BEAR_SIGNAL: NEUTRAL (if evidence is genuinely weak)."""

_FACILITATOR_SYSTEM = """You are the Lead Portfolio Manager facilitating a bull-bear debate.
You have heard both the bull and bear cases. Your job is to reach a final, objective verdict.
Weigh the quality of arguments, not just their quantity. Strong technical signals outweigh weak opinions.
Output format (strictly follow this):
FINAL_SIGNAL: BUY|SELL|HOLD|NEUTRAL
CONFIDENCE: HIGH|MEDIUM|LOW
VERDICT: [One clear paragraph explaining your reasoning, referencing specific points from each side]
SUMMARY: [One sentence summary suitable for an executive report]"""


# ── Public API ────────────────────────────────────────────────────────────────

async def run_debate(
    symbol: str,
    strategy_signals: list,        # list[SignalResult]
    technical_summary: str,
    fundamental_summary: str,
    sector_summary: str,
    weighted_conviction_score: float,
    fii_summary: str = "",
) -> DebateResult:
    """
    Run the three-agent debate and return a DebateResult.

    Falls back gracefully to a neutral DebateResult if LLM calls fail.
    """
    from llm import complete

    context = _build_context(
        symbol=symbol,
        strategy_signals=strategy_signals,
        technical_summary=technical_summary,
        fundamental_summary=fundamental_summary,
        sector_summary=sector_summary,
        weighted_score=weighted_conviction_score,
        fii_summary=fii_summary,
    )

    # ── Bull case ──────────────────────────────────────────────────────────────
    bull_case = ""
    try:
        bull_case = await complete(
            prompt=f"Analyse this stock and build the bull case:\n\n{context}",
            system=_BULL_SYSTEM,
            max_tokens=400,
        )
    except Exception as exc:
        logger.warning("debate.bull_agent_failed", symbol=symbol, error=str(exc))
        bull_case = "▲ Bull case unavailable (LLM error).\nBULL_SIGNAL: NEUTRAL"

    # ── Bear case ──────────────────────────────────────────────────────────────
    bear_case = ""
    try:
        bear_case = await complete(
            prompt=f"Analyse this stock and build the bear case:\n\n{context}",
            system=_BEAR_SYSTEM,
            max_tokens=400,
        )
    except Exception as exc:
        logger.warning("debate.bear_agent_failed", symbol=symbol, error=str(exc))
        bear_case = "▼ Bear case unavailable (LLM error).\nBEAR_SIGNAL: NEUTRAL"

    # ── Facilitator verdict ────────────────────────────────────────────────────
    facilitator_prompt = (
        f"Stock: {symbol}\n\n"
        f"Quantitative conviction score: {weighted_conviction_score:.3f}\n\n"
        f"**BULL CASE:**\n{bull_case}\n\n"
        f"**BEAR CASE:**\n{bear_case}\n\n"
        f"Weigh both cases. Reach your final verdict."
    )

    facilitator_verdict = ""
    final_signal = _map_score_to_signal(weighted_conviction_score)
    confidence_delta = 0.0
    debate_summary = ""

    try:
        facilitator_verdict = await complete(
            prompt=facilitator_prompt,
            system=_FACILITATOR_SYSTEM,
            max_tokens=600,
        )
        # Parse the structured output
        final_signal, confidence_delta, debate_summary = _parse_facilitator(
            facilitator_verdict, weighted_conviction_score
        )
    except Exception as exc:
        logger.warning("debate.facilitator_failed", symbol=symbol, error=str(exc))
        facilitator_verdict = "Facilitator unavailable. Using quantitative score."
        debate_summary = f"Signal based on quantitative score {weighted_conviction_score:.3f}."

    return DebateResult(
        bull_case=bull_case,
        bear_case=bear_case,
        facilitator_verdict=facilitator_verdict,
        final_signal=final_signal,
        confidence_delta=confidence_delta,
        debate_summary=debate_summary,
    )


# ── Helpers ────────────────────────────────────────────────────────────────────

def _build_context(
    symbol: str,
    strategy_signals: list,
    technical_summary: str,
    fundamental_summary: str,
    sector_summary: str,
    weighted_score: float,
    fii_summary: str,
) -> str:
    """Build the shared context block for all three agents."""
    buy_count = sum(1 for s in strategy_signals if s.signal == "BUY")
    sell_count = sum(1 for s in strategy_signals if s.signal == "SELL")
    total = len(strategy_signals)

    lines = [
        f"Symbol: {symbol}",
        f"Quantitative conviction score: {weighted_score:.3f} (range -1 to +1)",
        f"Strategy consensus: {buy_count}/{total} BUY | {sell_count}/{total} SELL",
        "",
        "Top confirming strategies:",
    ]
    for s in strategy_signals:
        if s.signal in ("BUY", "SELL") and s.strength > 0.4:
            lines.append(f"  • {s.strategy}: {s.signal} (strength={s.strength:.2f}) — {s.rationale[:80]}")

    lines.extend([
        "",
        f"Technical: {technical_summary[:300]}",
        f"Fundamental: {fundamental_summary[:200]}",
        f"Sector: {sector_summary[:150]}",
    ])
    if fii_summary:
        lines.append(f"Institutional flows: {fii_summary[:200]}")

    return "\n".join(lines)


def _parse_facilitator(verdict_text: str, fallback_score: float) -> tuple[str, float, str]:
    """
    Parse the facilitator's structured output.

    Returns (final_signal, confidence_delta, debate_summary).
    """
    signal = _map_score_to_signal(fallback_score)
    confidence_delta = 0.5
    summary = ""

    for line in verdict_text.splitlines():
        upper = line.strip().upper()
        if upper.startswith("FINAL_SIGNAL:"):
            raw_sig = line.split(":", 1)[1].strip().upper()
            if raw_sig in ("BUY", "SELL", "HOLD", "NEUTRAL"):
                signal = raw_sig
        elif upper.startswith("CONFIDENCE:"):
            conf_str = line.split(":", 1)[1].strip().upper()
            confidence_delta = {"HIGH": 0.9, "MEDIUM": 0.6, "LOW": 0.3}.get(conf_str, 0.5)
        elif upper.startswith("SUMMARY:"):
            summary = line.split(":", 1)[1].strip()

    if not summary:
        summary = f"Facilitator reached {signal} verdict on {symbol_placeholder}."

    return signal, confidence_delta, summary


# Replace placeholder with actual symbol in parse function
_PLACEHOLDER = "the stock"
symbol_placeholder = _PLACEHOLDER


def _map_score_to_signal(score: float) -> str:
    if score >= 0.4:
        return "BUY"
    if score <= -0.4:
        return "SELL"
    if abs(score) > 0.1:
        return "HOLD"
    return "NEUTRAL"
