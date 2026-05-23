from __future__ import annotations

import json
from typing import Any

import structlog

from analysis.api.schemas import (
    CollationRequest,
    CollationResponse,
    Conviction,
    PositionSizing,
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

    # ── FII/DII flow intelligence (best-effort) ────────────────────────────────
    fii_signal_str: str | None = None
    fii_summary_text = ""
    try:
        from analysis.market_intelligence.fii_dii import get_flow_analysis, format_flow_summary
        flow = get_flow_analysis(days=10)
        fii_signal_str = flow.signal
        fii_summary_text = format_flow_summary(flow)
    except Exception as exc:
        logger.debug("collation.fii_dii_unavailable", symbol=req.symbol, error=str(exc))

    report_prompt = (
        f"Generate an institutional-quality analysis report for {req.symbol}.\n\n"
        f"Quantitative conviction score: {conviction_score:.3f} (range -1 to +1)\n"
        f"Preliminary signal: {final_signal} with {conviction} conviction\n\n"
        f"Strategy Matrix:\n{signal_matrix_text}\n\n"
        f"Technical Summary: {technical_summary}\n\n"
        f"Fundamental Summary: {fundamental_summary}\n\n"
        f"Sector Summary: {sector_summary}\n\n"
        + (f"Institutional Flow:\n{fii_summary_text}\n\n" if fii_summary_text else "")
        + "Produce the full report in Markdown. Include target price and stop-loss estimates based on ATR."
    )

    try:
        report_markdown = await complete(prompt=report_prompt, system=REPORT_GENERATION_SYSTEM, max_tokens=2048)
    except Exception as exc:
        logger.warning("collation.report_gen_error", symbol=req.symbol, error=str(exc))
        report_markdown = f"# {req.symbol} Analysis\n\nSignal: **{final_signal}** | Conviction: **{conviction}**\n\n{technical_summary}"

    # ── Multi-agent debate (replaces LLM signal when debate has high confidence) ─
    try:
        from analysis.collation.debate import run_debate
        debate = await run_debate(
            symbol=req.symbol,
            strategy_signals=strategy_signals,
            technical_summary=technical_summary,
            fundamental_summary=fundamental_summary,
            sector_summary=sector_summary,
            weighted_conviction_score=conviction_score,
            fii_summary=fii_summary_text,
        )
        # Only override if debate has sufficient confidence
        if debate.confidence_delta >= 0.6 and debate.final_signal != final_signal:
            logger.info(
                "collation.debate_override",
                symbol=req.symbol,
                old_signal=final_signal,
                new_signal=debate.final_signal,
            )
            final_signal = debate.final_signal  # type: ignore[assignment]
        # Append debate summary to the report
        if debate.debate_summary:
            report_markdown += f"\n\n## Analyst Debate\n\n**Verdict:** {debate.debate_summary}\n\n**Bull Case:**\n{debate.bull_case}\n\n**Bear Case:**\n{debate.bear_case}"
    except Exception as exc:
        logger.debug("collation.debate_skipped", symbol=req.symbol, error=str(exc))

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

    # ── 7. Multi-method stop-loss (overrides ATR-only) ─────────────────────────
    trailing_stop_price: float | None = None
    try:
        from analysis.risk.stop_loss import recommended_stop
        stop_result = recommended_stop(df, entry=last_close, direction="BUY" if final_signal == "BUY" else "SELL")
        stop_loss = stop_result.stop_price
        # ATR-based target: 2× the stop distance
        stop_dist = abs(last_close - stop_loss)
        if final_signal == "BUY":
            target_price = round(last_close + stop_dist * 2.0, 2)
            trailing_stop_price = round(last_close - (stop_dist * 3.0), 2)
        elif final_signal == "SELL":
            target_price = round(last_close - stop_dist * 2.0, 2)
            trailing_stop_price = round(last_close + (stop_dist * 3.0), 2)
    except Exception as exc:
        logger.debug("collation.stop_loss_fallback", symbol=req.symbol, error=str(exc))

    # ── 8. Position sizing ─────────────────────────────────────────────────────
    position_sizing: PositionSizing | None = None
    if final_signal in ("BUY", "SELL") and stop_loss and target_price:
        try:
            from config.settings import settings
            from analysis.risk.position_sizing import atr_based as ps_atr
            capital = getattr(settings, "default_capital", 200_000.0)
            ps = ps_atr(
                entry=last_close,
                data=df,
                direction=final_signal,  # type: ignore[arg-type]
                capital=capital,
                risk_pct=0.02,
                reward_ratio=2.0,
            )
            position_sizing = PositionSizing(
                method=ps.method,
                shares=ps.shares,
                capital_required=ps.capital_required,
                risk_amount=ps.risk_amount,
                risk_pct_of_capital=ps.risk_pct_of_capital,
                risk_reward=ps.risk_reward,
                trailing_stop=ps.trailing_stop,
                warnings=ps.warnings,
            )
        except Exception as exc:
            logger.debug("collation.position_sizing_error", symbol=req.symbol, error=str(exc))

    # ── 9. Multi-timeframe confluence ──────────────────────────────────────────
    mtf_score: int | None = None
    if final_signal in ("BUY", "SELL"):
        try:
            from analysis.multi_timeframe import compute_mtf_score
            mtf = await compute_mtf_score(symbol=req.symbol, direction=final_signal)
            mtf_score = mtf.mtf_score
            # Downgrade to HALF conviction if MTF score is weak
            if mtf_score <= 2 and conviction == "HIGH":
                conviction = "MEDIUM"
                logger.info(
                    "collation.mtf_downgrade",
                    symbol=req.symbol,
                    mtf_score=mtf_score,
                )
        except Exception as exc:
            logger.debug("collation.mtf_error", symbol=req.symbol, error=str(exc))

    return CollationResponse(
        symbol=req.symbol,
        final_signal=final_signal,
        conviction=conviction,
        conviction_score=round(conviction_score, 4),
        target_price=target_price,
        stop_loss=stop_loss,
        trailing_stop=trailing_stop_price,
        position_sizing=position_sizing,
        mtf_score=mtf_score,
        fii_signal=fii_signal_str,
        investment_thesis=investment_thesis,
        risk_factors=risk_factors,
        strategy_matrix=strategy_signals,
        technical_summary=technical_summary,
        fundamental_summary=fundamental_summary,
        sector_summary=sector_summary,
        report_markdown=report_markdown,
    )
