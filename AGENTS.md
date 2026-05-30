# TradingDesk — Agent Brain

> **FIRST READ: Every AI agent, prompt, or code change must read this file before acting.**
> This is the living memory of the TradingDesk trading system. It evolves automatically
> after every workflow run and every trade outcome resolved.

---

## How to Use This File

1. Read `## Current State` to understand where the system stands today
2. Read `## Architecture Decisions` to understand why things are built the way they are
3. Check `context/strategy_performance.json` for current strategy weights
4. Check `context/market_patterns.md` for observed market patterns
5. After any significant code change, append to `context/decisions/`
6. After any trade outcome, the system auto-updates `context/symbols/` and this file

---

## Current State

- Last run: Not yet run
- Symbols analyzed: 0
- BUY signals: 0
- SELL signals: 0
- High conviction: 0
- Top signal: N/A

---

## System Architecture (Know Before Changing)

```
Streamlit Dashboard (8501)
    │ HTTP
FastAPI Analysis Engine (8000)
    │
Workflow Orchestrator  ──► Risk Gate (pre-analysis block)
    │                  ──► 17 Strategy Evaluators
    │                  ──► Technical Analysis (pandas-ta)
    │                  ──► Fundamental Analysis (LLM)
    │                  ──► Sector Analysis (LLM)
    │                  ──► FII/DII Flow Intelligence (NSE API)
    │                  ──► Multi-Agent Debate (Bull + Bear + Facilitator)
    │                  ──► Multi-Timeframe Confluence Scoring
    │                  ──► Collation + Conviction Score + Position Sizing
    │
    ├─► reports/YYYY-MM-DD/SYMBOL.json   (file-based report archive)
    ├─► SQLite trade_log                  (auto outcome tracking)
    ├─► LanceDB memory/vectordb           (semantic RAG)
    └─► context/                               (this folder — structured brain)
```

**Data flow:** yfinance → Risk Gate → indicators → 17 signals → FII/DII context → LLM debate → MTF scoring → LLM report → persist → dashboard

---

## Strategy Performance Summary

> Source of truth: `context/strategy_performance.json`
> Updated automatically after each workflow run once outcomes accumulate.

| Strategy | Default Weight | Status |
|---|---|---|
| Supertrend + ADX | 0.80 | Default (no data yet) |
| EMA Crossover | 0.75 | Default (no data yet) |
| MACD Trend Continuation | 0.75 | Default (no data yet) |
| Opening Range Breakout | 0.70 | Default (no data yet) |
| CPR Breakout | 0.70 | Default (no data yet) |
| RSI Regime | 0.70 | Default (no data yet) |
| Donchian Channel Breakout | 0.70 | Default (no data yet) |
| RSI Divergence | 0.70 | Default (no data yet) |
| VWAP Mean Reversion | 0.65 | Default (no data yet) |
| VWAP Trend Follow | 0.65 | Default (no data yet) |
| Bollinger Band Squeeze | 0.65 | Default (no data yet) |
| OI + Price Breakout | 0.65 | Default (no data yet) |
| Fibonacci Retracement | 0.65 | Default (no data yet) |
| NR7 Volatility Breakout | 0.60 | Default (no data yet) |
| Gap and Go | 0.60 | Default (no data yet) |
| Pairs Statistical Arb | 0.55 | Default (no data yet) |
| Expiry Calendar Effect | 0.50 | Default (no data yet) |

---

## Architecture Decisions

See `context/decisions/` for full decision logs.

| Date | Decision | Rationale |
|---|---|---|
| 2026-05-23 | Parked OpenClaw/Telegram. Self-contained workflow instead. | Simpler ops, no Node.js dependency, dashboard-first UX. |
| 2026-05-23 | Reports as files (JSON) + SQLite trade log + LanceDB vectors | Three tiers: human-readable files, relational queries, semantic search. |
| 2026-05-23 | Auto outcome tracking via price comparison vs target/stop | No manual entry needed; system resolves WIN/LOSS autonomously. |
| 2026-05-23 | Dynamic strategy weights from trade log win rates | Weights evolve as data accumulates; min 10 trades before adjusting. |
| 2026-05-23 | Risk Gate before any LLM call | Avoids wasting LLM budget on illiquid/circuit-breaker stocks; hard block on INSUFFICIENT_DATA. |
| 2026-05-23 | Multi-agent debate (Bull + Bear + Facilitator) | Reduces single-LLM confirmation bias; only overrides signal if confidence_delta ≥ 0.6. |
| 2026-05-23 | Multi-timeframe confluence scoring (0–6) | Prevents counter-trend entries on weekly; HIGH conviction auto-downgraded if MTF score ≤ 2. |
| 2026-05-23 | FII/DII flow from NSE public API (no key required) | Institutional flow context in every report without API cost; graceful fallback if NSE rate-limits. |
| 2026-05-23 | Backtest as walk-forward simulation on all 17 strategies | No look-ahead; same scoring pipeline as live analysis; validates conviction threshold before use. |

---

## What Works (Learnings)

> See `context/learnings/what_worked.md` for detail.

- Supertrend + ADX is the most reliable swing signal (per design, high confidence)
- EMA Crossover + MACD combination = strong confluence signal

---

## What Failed (Anti-patterns to Avoid)

> See `context/learnings/what_failed.md` for detail.

- OI + Price Breakout can give false signals on illiquid stocks
- Pairs Arb only meaningful for correlated sector peers (same sector mandatory)

---

## Rules for AI Agents Working on This Codebase

1. **All LLM calls** go through `llm/provider.py` — never instantiate clients directly
2. **All data access** goes through `data/providers/` — never import `yfinance` directly in analysis code
3. **All strategies** must extend `BaseStrategy` and return `SignalResult.neutral()` on bad data
4. **All workflow state** is written to `context/` — never store agent memory elsewhere
5. **Config** comes from `config/settings.py` — never `os.environ` directly
6. **After any significant change**, update `context/decisions/` with a dated entry
7. **Dynamic weights** live in `context/strategy_performance.json` — do not hardcode new weights in `weights.py`

---

## Current Watchlist

> Source: `data/watchlist.json` — editable via the Watchlist Manager page in the dashboard.

RELIANCE.NS, INFY.NS, HDFCBANK.NS, TCS.NS, ICICIBANK.NS,
SBIN.NS, BAJFINANCE.NS, WIPRO.NS, SUNPHARMA.NS, MARUTI.NS

---

## Links

- Strategy evaluators: `engine/strategies/` (15 files)
- Workflow orchestrator: `workflow/orchestrator.py`
- API routes: `api/routes/workflow.py`
- Dashboard: `dashboard/app.py`
- Settings: `config/settings.py`
- DB models: `data/models/__init__.py`
