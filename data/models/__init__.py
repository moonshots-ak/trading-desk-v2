from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Index, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class AnalysisReport(Base):
    """Persisted analysis report for a symbol (used for RAG and performance tracking)."""
    __tablename__ = "analysis_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(String(50), nullable=False)  # full | technical | fundamental
    timeframe: Mapped[str] = mapped_column(String(20), nullable=False)    # intraday | swing | positional | long_term
    signal: Mapped[str] = mapped_column(String(10), nullable=False)       # BUY | SELL | HOLD | NEUTRAL
    conviction: Mapped[str] = mapped_column(String(10), nullable=False)   # HIGH | MEDIUM | LOW
    report_json: Mapped[str] = mapped_column(Text, nullable=False)        # full report as JSON string
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_reports_symbol_created", "symbol", "created_at"),
    )


class StrategyPerformance(Base):
    """Tracks strategy signal accuracy over time for auto-weighting."""
    __tablename__ = "strategy_performance"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    strategy_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    signal: Mapped[str] = mapped_column(String(10), nullable=False)
    signal_price: Mapped[float] = mapped_column(Float, nullable=False)
    outcome_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    outcome_confirmed: Mapped[bool | None] = mapped_column(nullable=True)
    signal_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    outcome_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_perf_strategy_symbol", "strategy_name", "symbol"),
    )


class TradeFeedback(Base):
    """Human feedback on trade suggestions (drives learning loop)."""
    __tablename__ = "trade_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    feedback: Mapped[str] = mapped_column(String(20), nullable=False)  # confirmed | rejected | neutral
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class TradeLog(Base):
    """
    Auto-tracked trade log. Every BUY/SELL signal from a workflow run is recorded here.
    Outcomes (WIN/LOSS) are resolved automatically on the next workflow run by
    comparing current price against target_price and stop_loss.
    """
    __tablename__ = "trade_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    signal_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    signal: Mapped[str] = mapped_column(String(10), nullable=False)        # BUY | SELL
    conviction: Mapped[str] = mapped_column(String(10), nullable=False)    # HIGH | MEDIUM | LOW
    conviction_score: Mapped[float] = mapped_column(Float, nullable=False)
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    target_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    stop_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    strategies_bullish: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    strategies_bearish: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    outcome: Mapped[str] = mapped_column(String(10), nullable=False, default="OPEN")  # OPEN | WIN | LOSS | SKIPPED
    outcome_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    outcome_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    report_path: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_tradelog_symbol_date", "symbol", "signal_date"),
        Index("ix_tradelog_outcome", "outcome"),
    )


class WorkflowRun(Base):
    """Records every workflow execution for history and audit."""
    __tablename__ = "workflow_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    symbols_analyzed: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_s: Mapped[float] = mapped_column(Float, nullable=False)
    run_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    results_json: Mapped[str] = mapped_column(Text, nullable=False)

