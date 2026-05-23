from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import structlog

from analysis.api.schemas import (
    CollationRequest,
    WorkflowRunResult,
    WorkflowSymbolResult,
)
from config.settings import settings

logger = structlog.get_logger(__name__)


# ─── Public entry point ───────────────────────────────────────────────────────

async def run_workflow(symbols: list[str] | None = None) -> WorkflowRunResult:
    """
    Run the full analysis pipeline for the watchlist (or a specific symbol list).

    Steps per symbol:
      1. Resolve any open trade outcomes from the trade log
      2. Fetch OHLCV via yfinance provider
      3. Run all 15 strategy evaluators
      4. Run technical, fundamental, sector analysis
      5. Generate LLM conviction report (collation)
      6. Persist report to reports/YYYY-MM-DD/SYMBOL.json
      7. Log BUY/SELL signals to SQLite trade log
      8. Update ai/ context files
    """
    from workflow.watchlist import load_watchlist

    start = time.monotonic()
    run_id = str(uuid.uuid4())
    run_at = datetime.now(timezone.utc)

    watchlist = load_watchlist()
    symbols_to_run = symbols or [item["symbol"] for item in watchlist["symbols"]]

    from data.db import SessionLocal
    db = SessionLocal()
    results: list[WorkflowSymbolResult] = []

    try:
        # Resolve outcomes for any previously open trades
        await _resolve_open_trades(db)

        # Analyse each symbol
        for symbol in symbols_to_run:
            logger.info("workflow.analyzing", symbol=symbol, run_id=run_id)
            try:
                result = await _analyze_symbol(symbol, run_id, db)
                results.append(result)
            except Exception as exc:
                logger.warning("workflow.symbol_failed", symbol=symbol, error=str(exc))
                results.append(WorkflowSymbolResult(
                    symbol=symbol,
                    final_signal="NEUTRAL",
                    conviction="LOW",
                    conviction_score=0.0,
                    strategies_bullish=0,
                    strategies_bearish=0,
                    error=str(exc),
                ))

        # Update AI context files with the latest run data
        _update_ai_context(db, results, run_id)

        workflow_result = WorkflowRunResult(
            run_id=run_id,
            symbols_analyzed=sum(1 for r in results if not r.error),
            results=results,
            duration_s=round(time.monotonic() - start, 2),
            run_at=run_at,
        )

        # Persist the run record to DB
        _persist_workflow_run(db, workflow_result)

        return workflow_result

    finally:
        db.close()


# ─── Symbol analysis ──────────────────────────────────────────────────────────

async def _analyze_symbol(symbol: str, run_id: str, db: Any) -> WorkflowSymbolResult:
    """Full pipeline for a single symbol."""
    from analysis.collation import generate_report
    from data.models import TradeLog
    from data.providers import get_provider

    # ── Pre-analysis Risk Gate ─────────────────────────────────────────────────
    risk_gate_warnings: list[str] = []
    try:
        provider_pre = get_provider()
        df_pre = await provider_pre.get_ohlcv(symbol=symbol, interval="1d", period="6mo")
        if not df_pre.empty:
            from analysis.risk.gate import check_risk_gate
            gate = check_risk_gate(symbol=symbol, data=df_pre)
            if not gate.allowed:
                logger.warning(
                    "workflow.risk_gate_blocked",
                    symbol=symbol,
                    reason=gate.block_reason,
                )
                return WorkflowSymbolResult(
                    symbol=symbol,
                    final_signal="NEUTRAL",
                    conviction="LOW",
                    conviction_score=0.0,
                    strategies_bullish=0,
                    strategies_bearish=0,
                    error=f"Risk gate blocked: {gate.block_reason}",
                )
            risk_gate_warnings = gate.warnings
            if gate.warnings:
                logger.info(
                    "workflow.risk_gate_warnings",
                    symbol=symbol,
                    warnings=gate.warnings,
                )
    except Exception as exc:
        logger.debug("workflow.risk_gate_error", symbol=symbol, error=str(exc))

    req = CollationRequest(
        symbol=symbol,
        include_fundamental=True,
        include_sector=True,
    )
    report = await generate_report(req)

    # Get current market price as the entry reference
    entry_price: float | None = None
    try:
        provider = get_provider()
        quote = await provider.get_quote(symbol)
        entry_price = (
            quote.get("price")
            or quote.get("last_price")
            or quote.get("regularMarketPrice")
        )
        if entry_price is not None:
            entry_price = float(entry_price)
    except Exception as exc:
        logger.warning("workflow.quote_failed", symbol=symbol, error=str(exc))

    # Persist report to the file system
    report_path = _persist_report(symbol, report)

    # Log actionable signals to the trade log
    bulls = sum(1 for s in report.strategy_matrix if s.signal == "BUY")
    bears = sum(1 for s in report.strategy_matrix if s.signal == "SELL")

    if report.final_signal in ("BUY", "SELL") and entry_price:
        trade = TradeLog(
            run_id=run_id,
            symbol=symbol,
            signal_date=datetime.now(timezone.utc),
            signal=report.final_signal,
            conviction=report.conviction,
            conviction_score=report.conviction_score,
            entry_price=entry_price,
            target_price=report.target_price,
            stop_loss=report.stop_loss,
            strategies_bullish=bulls,
            strategies_bearish=bears,
            outcome="OPEN",
            report_path=report_path,
        )
        db.add(trade)
        db.commit()

    return WorkflowSymbolResult(
        symbol=symbol,
        final_signal=report.final_signal,
        conviction=report.conviction,
        conviction_score=report.conviction_score,
        entry_price=entry_price,
        target_price=report.target_price,
        stop_loss=report.stop_loss,
        strategies_bullish=bulls,
        strategies_bearish=bears,
        report_path=report_path,
    )


# ─── Report persistence ───────────────────────────────────────────────────────

def _persist_report(symbol: str, report: Any) -> str:
    """Save report JSON to reports/YYYY-MM-DD/SYMBOL.json."""
    date_str = datetime.now().strftime("%Y-%m-%d")
    report_dir = Path(settings.reports_dir) / date_str
    report_dir.mkdir(parents=True, exist_ok=True)

    safe_symbol = symbol.replace(".", "_").replace("/", "_")
    report_path = report_dir / f"{safe_symbol}.json"
    report_path.write_text(report.model_dump_json(indent=2))

    logger.info("workflow.report_saved", symbol=symbol, path=str(report_path))
    return str(report_path)


# ─── Trade outcome resolution ─────────────────────────────────────────────────

async def _resolve_open_trades(db: Any) -> None:
    """
    Check current prices for all OPEN trades and auto-resolve to WIN or LOSS
    when the price has hit the target or stop-loss level.
    """
    from data.models import TradeLog
    from data.providers import get_provider

    open_trades = db.query(TradeLog).filter(TradeLog.outcome == "OPEN").all()
    if not open_trades:
        return

    provider = get_provider()

    # Group by symbol to minimise API calls
    by_symbol: dict[str, list[Any]] = {}
    for trade in open_trades:
        by_symbol.setdefault(trade.symbol, []).append(trade)

    resolved = 0
    for symbol, trades in by_symbol.items():
        try:
            quote = await provider.get_quote(symbol)
            current_price: float | None = (
                quote.get("price")
                or quote.get("last_price")
                or quote.get("regularMarketPrice")
            )
            if not current_price:
                continue

            current_price = float(current_price)

            for trade in trades:
                outcome: str | None = None
                if trade.signal == "BUY":
                    if trade.target_price and current_price >= trade.target_price:
                        outcome = "WIN"
                    elif trade.stop_loss and current_price <= trade.stop_loss:
                        outcome = "LOSS"
                elif trade.signal == "SELL":
                    if trade.target_price and current_price <= trade.target_price:
                        outcome = "WIN"
                    elif trade.stop_loss and current_price >= trade.stop_loss:
                        outcome = "LOSS"

                if outcome:
                    trade.outcome = outcome
                    trade.outcome_price = current_price
                    trade.outcome_date = datetime.now(timezone.utc)
                    resolved += 1

        except Exception as exc:
            logger.warning("workflow.resolve_error", symbol=symbol, error=str(exc))

    if resolved:
        db.commit()
        logger.info("workflow.trades_resolved", count=resolved)


# ─── AI context updates ───────────────────────────────────────────────────────

def _update_ai_context(db: Any, results: list[WorkflowSymbolResult], run_id: str) -> None:
    """Write updated learnings and summaries to the ai/ folder after a run."""
    ai_dir = Path(settings.ai_dir)

    # 1. Recompute and save strategy performance
    try:
        perf = _compute_strategy_performance(db)
        perf_file = ai_dir / "context" / "strategy_performance.json"
        perf_file.parent.mkdir(parents=True, exist_ok=True)
        perf_file.write_text(json.dumps(perf, indent=2))
    except Exception as exc:
        logger.warning("workflow.ai_perf_failed", error=str(exc))

    # 2. Per-symbol summaries and trade history
    for result in results:
        if result.error:
            continue
        try:
            sym_dir = ai_dir / "symbols" / result.symbol.replace(".", "_")
            sym_dir.mkdir(parents=True, exist_ok=True)

            (sym_dir / "summary.md").write_text(
                f"# {result.symbol} — {datetime.now().strftime('%Y-%m-%d')}\n\n"
                f"**Signal:** {result.final_signal} | **Conviction:** {result.conviction} "
                f"| **Score:** {result.conviction_score:.3f}\n\n"
                f"**Entry:** ₹{result.entry_price or 'N/A'} | "
                f"**Target:** ₹{result.target_price or 'N/A'} | "
                f"**Stop:** ₹{result.stop_loss or 'N/A'}\n\n"
                f"**Consensus:** {result.strategies_bullish} bullish / "
                f"{result.strategies_bearish} bearish out of 15 strategies\n"
            )

            hist_file = sym_dir / "trade_history.jsonl"
            with hist_file.open("a") as f:
                json.dump({
                    "date": datetime.now(timezone.utc).isoformat(),
                    "run_id": run_id,
                    "signal": result.final_signal,
                    "conviction": result.conviction,
                    "score": result.conviction_score,
                    "entry": result.entry_price,
                    "target": result.target_price,
                    "stop": result.stop_loss,
                }, f)
                f.write("\n")
        except Exception as exc:
            logger.warning("workflow.ai_symbol_failed", symbol=result.symbol, error=str(exc))

    # 3. Update the top-level AGENTS.md current state
    _update_agents_md(results)


def _compute_strategy_performance(db: Any) -> dict[str, Any]:
    """
    Calculate per-strategy win rates from resolved StrategyPerformance rows.
    Dynamic weights are applied only when a strategy has ≥10 resolved trades.
    """
    from analysis.collation.weights import STRATEGY_WEIGHTS
    from data.models import StrategyPerformance

    rows = db.query(StrategyPerformance).filter(
        StrategyPerformance.outcome_confirmed.isnot(None)
    ).all()

    stats: dict[str, dict[str, int]] = {}
    for row in rows:
        name = row.strategy_name
        if name not in stats:
            stats[name] = {"total": 0, "wins": 0}
        stats[name]["total"] += 1
        if row.outcome_confirmed:
            stats[name]["wins"] += 1

    result: dict[str, Any] = {
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "strategies": {},
        "weights": {},
    }

    for name, default_weight in STRATEGY_WEIGHTS.items():
        s = stats.get(name, {"total": 0, "wins": 0})
        total = s["total"]
        wins = s["wins"]
        win_rate = wins / total if total > 0 else None

        # Adjust weight only once there is enough data (≥10 trades)
        if win_rate is not None and total >= 10:
            dynamic_weight = round(
                max(0.3, min(0.9, default_weight * (win_rate / 0.55))), 3
            )
        else:
            dynamic_weight = default_weight

        result["strategies"][name] = {
            "weight": dynamic_weight,
            "total_signals": total,
            "wins": wins,
            "losses": total - wins,
            "win_rate": round(win_rate, 3) if win_rate is not None else None,
        }
        result["weights"][name] = dynamic_weight

    return result


def _update_agents_md(results: list[WorkflowSymbolResult]) -> None:
    """Update the ## Current State section of AGENTS.md with the latest run summary."""
    agents_file = Path("AGENTS.md")
    if not agents_file.exists():
        return

    content = agents_file.read_text()

    buy_count = sum(1 for r in results if r.final_signal == "BUY" and not r.error)
    sell_count = sum(1 for r in results if r.final_signal == "SELL" and not r.error)
    high_conv = sum(1 for r in results if r.conviction == "HIGH" and not r.error)
    valid = [r for r in results if not r.error]
    top = max(valid, key=lambda r: abs(r.conviction_score), default=None)

    new_state = (
        "## Current State\n"
        f"- Last run: {datetime.now().strftime('%Y-%m-%d %H:%M IST')}\n"
        f"- Symbols analyzed: {len(valid)}\n"
        f"- BUY signals: {buy_count}\n"
        f"- SELL signals: {sell_count}\n"
        f"- High conviction: {high_conv}\n"
        f"- Top signal: {top.symbol if top else 'N/A'}\n"
    )

    updated = re.sub(
        r"## Current State\n.*?(?=\n## |\Z)",
        new_state + "\n",
        content,
        flags=re.DOTALL,
    )
    agents_file.write_text(updated)


def _persist_workflow_run(db: Any, result: WorkflowRunResult) -> None:
    """Store the full workflow run record in the DB for history queries."""
    from data.models import WorkflowRun

    run = WorkflowRun(
        run_id=result.run_id,
        symbols_analyzed=result.symbols_analyzed,
        duration_s=result.duration_s,
        run_at=result.run_at,
        results_json=result.model_dump_json(),
    )
    db.add(run)
    db.commit()
