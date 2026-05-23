from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from analysis.api.schemas import (
    TradeLogEntry,
    TradeLogResponse,
    WatchlistItem,
    WatchlistResponse,
    WorkflowRunRequest,
    WorkflowRunResult,
)
from config.settings import settings
from data.db import get_db

router = APIRouter(prefix="/workflow", tags=["workflow"])


# ─── Watchlist ────────────────────────────────────────────────────────────────

@router.get("/watchlist", response_model=WatchlistResponse)
def get_watchlist() -> WatchlistResponse:
    """Return the current watchlist."""
    from workflow.watchlist import load_watchlist
    data = load_watchlist()
    return WatchlistResponse(
        symbols=[WatchlistItem(**item) for item in data.get("symbols", [])]
    )


@router.put("/watchlist", response_model=WatchlistResponse)
def update_watchlist(body: WatchlistResponse) -> WatchlistResponse:
    """Replace the entire watchlist."""
    from workflow.watchlist import replace_watchlist
    data = replace_watchlist([item.model_dump() for item in body.symbols])
    return WatchlistResponse(
        symbols=[WatchlistItem(**item) for item in data.get("symbols", [])]
    )


@router.post("/watchlist/{symbol}", response_model=WatchlistResponse)
def add_to_watchlist(symbol: str, name: str = "", sector: str = "") -> WatchlistResponse:
    """Add a symbol to the watchlist."""
    from workflow.watchlist import add_symbol
    data = add_symbol(symbol, name=name, sector=sector)
    return WatchlistResponse(
        symbols=[WatchlistItem(**item) for item in data.get("symbols", [])]
    )


@router.delete("/watchlist/{symbol}", response_model=WatchlistResponse)
def remove_from_watchlist(symbol: str) -> WatchlistResponse:
    """Remove a symbol from the watchlist."""
    from workflow.watchlist import remove_symbol
    data = remove_symbol(symbol)
    return WatchlistResponse(
        symbols=[WatchlistItem(**item) for item in data.get("symbols", [])]
    )


# ─── Workflow execution ───────────────────────────────────────────────────────

@router.post("/run", response_model=WorkflowRunResult)
async def run_workflow(req: WorkflowRunRequest) -> WorkflowRunResult:
    """
    Trigger a full workflow run.

    Pass `symbols` to analyse specific tickers; omit (or pass null) to run
    the entire watchlist. BUY/SELL signals are persisted to the trade log.
    Outcomes of previously OPEN trades are resolved automatically before
    the new analysis begins.
    """
    from workflow.orchestrator import run_workflow as _run
    try:
        return await _run(symbols=req.symbols)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ─── Workflow history ─────────────────────────────────────────────────────────

@router.get("/history", response_model=list[WorkflowRunResult])
def get_workflow_history(limit: int = 10, db: Session = Depends(get_db)) -> list[WorkflowRunResult]:
    """Return the most recent workflow run results."""
    from data.models import WorkflowRun

    runs = (
        db.query(WorkflowRun)
        .order_by(WorkflowRun.run_at.desc())
        .limit(limit)
        .all()
    )
    return [WorkflowRunResult.model_validate_json(r.results_json) for r in runs]


# ─── Trade log ────────────────────────────────────────────────────────────────

@router.get("/tradelog", response_model=TradeLogResponse)
def get_trade_log(
    symbol: str | None = None,
    outcome: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
) -> TradeLogResponse:
    """Return trade log entries, optionally filtered by symbol or outcome."""
    from data.models import TradeLog

    q = db.query(TradeLog)
    if symbol:
        q = q.filter(TradeLog.symbol == symbol.upper())
    if outcome:
        q = q.filter(TradeLog.outcome == outcome.upper())
    total = q.count()
    rows = q.order_by(TradeLog.signal_date.desc()).limit(limit).all()

    entries = [
        TradeLogEntry(
            id=r.id,
            run_id=r.run_id,
            symbol=r.symbol,
            signal_date=r.signal_date,
            signal=r.signal,
            conviction=r.conviction,
            conviction_score=r.conviction_score,
            entry_price=r.entry_price,
            target_price=r.target_price,
            stop_loss=r.stop_loss,
            strategies_bullish=r.strategies_bullish,
            strategies_bearish=r.strategies_bearish,
            outcome=r.outcome,
            outcome_price=r.outcome_price,
            outcome_date=r.outcome_date,
            report_path=r.report_path,
        )
        for r in rows
    ]
    return TradeLogResponse(entries=entries, total=total)


# ─── Report browser ───────────────────────────────────────────────────────────

@router.get("/reports")
def list_reports() -> dict:
    """List all available report dates and symbols."""
    reports_root = Path(settings.reports_dir)
    if not reports_root.exists():
        return {"dates": []}

    index: list[dict] = []
    for date_dir in sorted(reports_root.iterdir(), reverse=True):
        if not date_dir.is_dir():
            continue
        symbols = [
            f.stem.replace("_", ".") for f in sorted(date_dir.glob("*.json"))
        ]
        if symbols:
            index.append({"date": date_dir.name, "symbols": symbols})

    return {"dates": index}


@router.get("/reports/{date}/{symbol}")
def get_report(date: str, symbol: str) -> dict:
    """Fetch a specific persisted report by date and symbol."""
    safe_symbol = symbol.replace(".", "_").replace("/", "_")
    report_path = Path(settings.reports_dir) / date / f"{safe_symbol}.json"
    if not report_path.exists():
        raise HTTPException(status_code=404, detail=f"Report not found: {date}/{symbol}")
    return json.loads(report_path.read_text())


# ─── Agent insights ───────────────────────────────────────────────────────────

@router.get("/agent-insights")
def get_agent_insights() -> dict:
    """Return the current AI brain state: strategy performance, patterns, decisions."""
    ai_dir = Path(settings.ai_dir)

    perf: dict = {}
    perf_file = ai_dir / "context" / "strategy_performance.json"
    if perf_file.exists():
        try:
            perf = json.loads(perf_file.read_text())
        except Exception:
            pass

    patterns = ""
    patterns_file = ai_dir / "context" / "market_patterns.md"
    if patterns_file.exists():
        patterns = patterns_file.read_text()

    decisions: list[dict] = []
    decisions_dir = ai_dir / "decisions"
    if decisions_dir.exists():
        for f in sorted(decisions_dir.glob("*.md"), reverse=True):
            decisions.append({"filename": f.name, "content": f.read_text()})

    agents_md = ""
    agents_file = Path("AGENTS.md")
    if agents_file.exists():
        agents_md = agents_file.read_text()

    return {
        "strategy_performance": perf,
        "market_patterns": patterns,
        "decisions": decisions,
        "agents_md": agents_md,
    }


# ─── Market Intelligence ──────────────────────────────────────────────────────

@router.get("/market-intelligence")
def get_market_intelligence() -> dict:
    """Return FII/DII flow intelligence from the NSE public API."""
    try:
        from analysis.market_intelligence.fii_dii import get_flow_analysis
        flow = get_flow_analysis(days=10)
        return {
            "fii_dii": {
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
                    for d in flow.days[:10]
                ],
            }
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ─── Morning Brief ────────────────────────────────────────────────────────────

@router.get("/morning-brief")
async def get_morning_brief() -> dict:
    """Generate and return the pre-market morning brief package."""
    try:
        from workflow.morning_brief import generate_morning_brief
        return await generate_morning_brief()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ─── Backtest ─────────────────────────────────────────────────────────────────

class BacktestRequest(BaseModel):
    symbol: str
    period: str = "2y"
    interval: str = "1d"
    initial_capital: float = 200_000.0
    risk_per_trade_pct: float = 0.02
    reward_ratio: float = 2.0
    min_conviction_score: float = 0.3
    max_hold_bars: int = 20
    strategy_names: list[str] | None = None


@router.post("/backtest")
async def run_backtest(req: BacktestRequest) -> dict:
    """
    Run a walk-forward backtest using all registered strategies.

    Returns full BacktestReport as JSON including:
    - Performance metrics (return, Sharpe, drawdown, win rate)
    - Trade log with entry/exit details
    - Equity curve
    """
    try:
        from analysis.backtest.engine import BacktestConfig, run_backtest as _run
        config = BacktestConfig(
            symbol=req.symbol,
            period=req.period,
            interval=req.interval,
            initial_capital=req.initial_capital,
            risk_per_trade_pct=req.risk_per_trade_pct,
            reward_ratio=req.reward_ratio,
            min_conviction_score=req.min_conviction_score,
            max_hold_bars=req.max_hold_bars,
            strategy_names=req.strategy_names,
        )
        report = await _run(config)
        return report.to_dict()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
