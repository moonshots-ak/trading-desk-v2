# Architecture Decision: Workflow-First, Dashboard-Centric

**Date:** 2026-05-23
**Status:** Accepted
**Author:** System

---

## Context

TradingDesk originally planned OpenClaw (Node.js) + Telegram as the primary interface for analysis delivery. This required running a separate Node.js daemon, managing Telegram bot tokens, and depending on an external orchestration tool.

## Decision

Park OpenClaw and Telegram integration. Replace with:

1. **Self-contained Python workflow engine** (`workflow/orchestrator.py`) that orchestrates the full analysis pipeline
2. **Dashboard-first UX** — all interaction through Streamlit pages (Run Analysis, Trade Log, Report Browser, Watchlist, Agent Insights)
3. **Manual trigger** via dashboard button — no scheduled automation for now
4. **AI folder** (`ai/`) as the structured, human-readable project brain that evolves with every trade

## Consequences

**Positive:**
- No Node.js dependency
- Single Python process (FastAPI + workflow)
- Dashboard becomes the single interface for everything
- AI folder gives version-controllable agent memory

**Negative:**
- No push notifications (Telegram removed)
- No scheduled runs (manual trigger only for now)
- Can add scheduler later via APScheduler if needed

## Files Changed

- Created: `workflow/orchestrator.py`, `workflow/watchlist.py`
- Created: `analysis/api/routes/workflow.py`
- Modified: `dashboard/app.py` (6 new pages)
- Modified: `data/models/__init__.py` (TradeLog, WorkflowRun)
- Modified: `analysis/collation/weights.py` (dynamic weights)
- Created: `ai/` folder structure + `AGENTS.md`
