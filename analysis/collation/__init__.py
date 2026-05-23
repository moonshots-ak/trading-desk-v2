from __future__ import annotations

import json
from typing import Any

import structlog

from analysis.api.schemas import (
    CollationRequest,
    CollationResponse,
    Conviction,
    Signal,
    SignalResult,
)
from analysis.collation.weights import SIGNAL_SCORE, get_effective_weights

logger = structlog.get_logger(__name__)


async def generate_report(req: CollationRequest) -> CollationResponse:
    """
    Orchestrate a full analysis for the requested symbol:
    1. Fetch OHLCV and run all 15 strategy evaluators
    2. Run technical analysis
    3. (Optional) Run fundamental analysis
    4. (Optional) Run sector analysis
    5. Compute weighted conviction score
    6. Generate final report via LLM
    """
    from analysis.fundamental import score_fundamentals, summarize_fundamentals
    from analysis.strategies import STRATEGY_REGISTRY
    from analysis.technical import compute_indicators, summarize as summarize_technical
    from data.providers import get_provider
    from llm import complete
    from llm.prompts import COLLATION_SYSTEM, REPORT_GENERATION_SYSTEM

    provider = get_provider()
    df = await provider.get_ohlcv(symbol=req.symbol, interval="1d", period="1y")

    if df.empty:
        raise ValueError(f"No market data found for symbol: {req.symbol}")

    # ── 1. Strategy signals ────────────────────────────────────────────────────
    strategy_signals: list[SignalResult] = []
    for strategy_cls in STRATEGY_REGISTRY:
        strategy = strategy_cls()
        result = strategy.evaluate(symbol=req.symbol, data=df)
        strategy_signals.append(result)

    # ── 2. Technical analysis ──────────────────────────────────────────────────
    indicators = compute_indicators(df)
    technical_summary, _ = await summarize_technical(req.symbol, indicators)

    # ── 3. Fundamental analysis ────────────────────────────────────────────────
    fundamental_summary = ""
    fundamental_score: dict[str, Any] = {}
    if req.include_fundamental:
        try:
            fundamentals = await provider.get_fundamentals(req.symbol)
            fundamental_summary = await summarize_fundamentals(req.symbol, fundamentals)
            fundamental_score = score_fundamentals(fundamentals)
        except Exception as exc:
            logger.warning("collation.fundamental_error", symbol=req.symbol, error=str(exc))
            fundamental_summary = "Fundamental data unavailable."

    # ── 4. Sector analysis ─────────────────────────────────────────────────────
    sector_summary = ""
    if req.include_sector:
        try:
            sector_info = await provider.get_fundamentals(req.symbol)
            sector_name = sector_info.get("sector", "")
            if sector_name:
                from analysis.sector import evaluate_sector
                sector_resp = await evaluate_sector(sector_name)
                sector_summary = sector_resp.llm_summary
        except Exception as exc:
            logger.warning("collation.sector_error", symbol=req.symbol, error=str(exc))
            sector_summary = "Sector analysis unavailable."

    # ── 5. Weighted conviction score ───────────────────────────────────────────
    effective_weights = get_effective_weights()
    weighted_sum = 0.0
    total_weight = 0.0
    for sig in strategy_signals:
        weight = effective_weights.get(sig.strategy, 0.6)
        score = SIGNAL_SCORE.get(sig.signal, 0.0)
        weighted_sum += weight * score * sig.strength
        total_weight += weight

    conviction_score = weighted_sum / total_weight if total_weight > 0 else 0.0

    # Map score to signal + conviction
    if conviction_score >= 0.4:
        final_signal: Signal = "BUY"
        conviction: Conviction = "HIGH" if conviction_score >= 0.65 else "MEDIUM"
    elif conviction_score <= -0.4:
        final_signal = "SELL"
        conviction = "HIGH" if conviction_score <= -0.65 else "MEDIUM"
    else:
        final_signal = "HOLD" if abs(conviction_score) > 0.1 else "NEUTRAL"
        conviction = "LOW"

    # ── 6. LLM final report ────────────────────────────────────────────────────
    signal_matrix_text = "\n".join(
        f"  {s.strategy}: {s.signal} (strength={s.strength:.2f}) — {s.rationale}"
        for s in strategy_signals
    )

    report_prompt = (
        f"Generate an institutional-quality analysis report for {req.symbol}.\n\n"
        f"Quantitative conviction score: {conviction_score:.3f} (range -1 to +1)\n"
        f"Preliminary signal: {final_signal} with {conviction} conviction\n\n"
        f"Strategy Matrix:\n{signal_matrix_text}\n\n"
        f"Technical Summary: {technical_summary}\n\n"
        f"Fundamental Summary: {fundamental_summary}\n\n"
        f"Sector Summary: {sector_summary}\n\n"
        f"Produce the full report in Markdown. Include target price and stop-loss estimates based on ATR."
    )

    try:
        report_markdown = await complete(prompt=report_prompt, system=REPORT_GENERATION_SYSTEM, max_tokens=2048)
    except Exception as exc:
        logger.warning("collation.report_gen_error", symbol=req.symbol, error=str(exc))
        report_markdown = f"# {req.symbol} Analysis\n\nSignal: **{final_signal}** | Conviction: **{conviction}**\n\n{technical_summary}"

    # Extract thesis bullets and risk factors from LLM (best-effort)
    investment_thesis = [f"{final_signal} signal with {conviction} conviction based on {sum(1 for s in strategy_signals if s.signal == final_signal)}/15 strategy confirmations."]
    risk_factors = ["Market risk", "Liquidity risk", "Macro/policy risk"]

    # Estimate target/stop from ATR
    atr = indicators.get("atr_14")
    last_close = df["close"].iloc[-1]
    target_price = round(last_close + 2 * atr, 2) if atr and final_signal == "BUY" else (
        round(last_close - 2 * atr, 2) if atr and final_signal == "SELL" else None
    )
    stop_loss = round(last_close - 1.5 * atr, 2) if atr and final_signal == "BUY" else (
        round(last_close + 1.5 * atr, 2) if atr and final_signal == "SELL" else None
    )

    return CollationResponse(
        symbol=req.symbol,
        final_signal=final_signal,
        conviction=conviction,
        conviction_score=round(conviction_score, 4),
        target_price=target_price,
        stop_loss=stop_loss,
        investment_thesis=investment_thesis,
        risk_factors=risk_factors,
        strategy_matrix=strategy_signals,
        technical_summary=technical_summary,
        fundamental_summary=fundamental_summary,
        sector_summary=sector_summary,
        report_markdown=report_markdown,
    )
