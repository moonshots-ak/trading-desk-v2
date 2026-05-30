# TradingDesk

AI-driven Indian Stock Market analysis hub. Evaluates stocks against 15 proven strategies, generates institutional-quality reports, and learns from every trade over time — all through a self-contained Python workflow and a Streamlit dashboard.

---

## Architecture

```
Streamlit Dashboard (8501)   ←→   FastAPI Analysis Engine (8000)
                                        │
                              Workflow Orchestrator
                                        │
                    ┌───────────────────┼───────────────────┐
                    │                   │                   │
             15 Strategies      Technical/Fundamental    Sector
             (signal matrix)    Analysis (LLM)          Analysis
                    │                   │                   │
                    └───────────────────┴───────────────────┘
                                        │
                          ┌─────────────┼──────────────┐
                          │             │              │
                   reports/        SQLite          context/ (brain)
                 (JSON files)    trade_log       AGENTS.md
                                              LanceDB (RAG)
```

---

## Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| Python | 3.11+ | `python3 --version` |

No Node.js, no Telegram bot, no external orchestration daemon required.

---

## 1. Clone & Environment Setup

```bash
# Clone the repo
git clone https://github.com/your-org/TradingDesk.git
cd TradingDesk

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Linux/Mac/WSL
# .venv\Scripts\activate    # Windows CMD

# Install all dependencies
pip install -e ".[dev]"
```

Or use the setup script (does all of the above):

```bash
chmod +x scripts/setup.sh
./scripts/setup.sh
```

---

## 2. Configure API Keys

```bash
# Copy the template
cp config/.env.example .env
```

Open `.env` and fill in the required values:

```env
# ── LLM (choose one or configure all) ──────────────────────
LLM_PROVIDER=gemini              # gemini | claude | github_models
LLM_MODEL=gemini/gemini-1.5-pro

GEMINI_API_KEY=...               # Google AI Studio → aistudio.google.com
ANTHROPIC_API_KEY=...            # Anthropic Console → console.anthropic.com
GITHUB_TOKEN=...                 # GitHub Settings → Developer Settings → PAT

# ── TradingView ─────────────────────────────────────────────
TRADINGVIEW_WEBHOOK_SECRET=...   # Any secret string you choose

# ── Data Provider ───────────────────────────────────────────
DATA_PROVIDER=yfinance           # Start with yfinance; switch to kite later

# ── Zerodha Kite (Phase 2 — leave blank for now) ────────────
KITE_API_KEY=
KITE_API_SECRET=
KITE_ACCESS_TOKEN=
```

> **Note:** `TELEGRAM_BOT_TOKEN` is no longer required. OpenClaw and Telegram integration
> are parked. Everything runs locally via the dashboard.

---

## 3. Start the FastAPI Analysis Engine

In a new terminal:

```bash
source .venv/bin/activate
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

Verify it's running:

```bash
curl http://localhost:8000/health
# → {"status":"ok","version":"0.1.0","timestamp":"..."}
```

Interactive API docs: **http://localhost:8000/docs**

---

## 4. Start the Streamlit Dashboard

```bash
source .venv/bin/activate
streamlit run dashboard/app.py
```

Open **http://localhost:8501** in your browser.

### Dashboard Pages

| Page | Description |
|---|---|
| 🔧 **Health Check** | Verify all API keys and connections |
| 📋 **Watchlist Manager** | Add/remove/edit the symbols analysed on each run |
| ▶ **Run Analysis** | Trigger the full workflow for the watchlist or a single symbol |
| 🎯 **Actionable Trades** | High-conviction BUY/SELL signals from the latest run |
| 📄 **Report Browser** | Browse and read all persisted analysis reports by date/symbol |
| 📊 **Trade Log** | All logged trades with auto-tracked WIN/LOSS outcomes |
| 🧠 **Agent Insights** | Strategy performance, market patterns, architecture decisions |
| **Market Overview** | Live quote + 6-month candlestick chart |
| **Strategy Analysis** | Run all 15 strategies for any symbol |
| **Full Report** | Generate a one-off institutional analysis report |
| **Sector Analysis** | Sector cyclical phase + rotation outlook |
| **Feedback** | Confirm/reject suggestions to train the learning loop |

---

## 5. Running Your First Analysis

1. Open the dashboard → **📋 Watchlist Manager**
2. Edit the default 10 symbols or add your own (e.g. `RELIANCE.NS`, `HDFCBANK.NS`)
3. Save the watchlist
4. Go to **▶ Run Analysis** → click **🚀 Run Now**
5. Wait for the pipeline to complete (≈2–5 min for 10 symbols with LLM calls)
6. Go to **🎯 Actionable Trades** to see BUY/SELL signals sorted by conviction
7. Go to **📄 Report Browser** to read the full institutional report for any symbol

### What Happens During a Run

```
For each symbol in the watchlist:
  1. Fetch 1 year of OHLCV from yfinance
  2. Compute 20+ technical indicators (EMA, RSI, MACD, ATR, Bollinger, etc.)
  3. Evaluate all 15 strategy evaluators → signal matrix
  4. Score fundamentals (P/E, P/B, ROE, debt ratio via yfinance)
  5. Analyse sector cyclical phase
  6. Look up past analysis in LanceDB memory (RAG context)
  7. Generate institutional-quality report via LLM
  8. Persist report → reports/YYYY-MM-DD/SYMBOL.json
  9. Log BUY/SELL signals → SQLite trade_log
  10. Update context/ brain files (symbol summary, strategy performance)

Before each run:
  → Resolve outcomes for any open trades (compare price vs target/stop-loss)
  → Auto-mark trades as WIN / LOSS / OPEN
```

---

## 6. Trade Log & Auto-Outcome Tracking

Every BUY or SELL signal is automatically logged with:
- Entry price (current market price at analysis time)
- Target price and stop-loss (calculated from ATR)
- Strategy consensus (how many of 15 agreed)
- Conviction score (-1.0 to +1.0)

On every subsequent run, the system fetches the current price for all OPEN trades and:
- Marks **WIN** if price ≥ target (BUY) or ≤ target (SELL)
- Marks **LOSS** if price ≤ stop-loss (BUY) or ≥ stop-loss (SELL)
- Leaves **OPEN** otherwise

View outcomes in the dashboard → **📊 Trade Log**.

---

## 7. Agent Evolution (Learning Loop)

The system gets smarter with every trade:

```
Trade outcome resolved (WIN/LOSS)
    │
    ▼
context/strategy_performance.json updated
    │  (win rate per strategy recalculated)
    ▼
engine/collation/weights.py reads dynamic weights
    │  (strategies with ≥10 trades get adjusted weight)
    ▼
Future analyses use evolved weights
```

The `context/` folder is the project brain:

| File | Auto-updated |
|---|---|
| `context/strategy_performance.json` | After every run |
| `context/market_patterns.md` | After LLM observes patterns |
| `context/symbols/SYMBOL/summary.md` | After each symbol analysis |
| `context/symbols/SYMBOL/trade_history.jsonl` | After each symbol analysis |
| `AGENTS.md` | After every run (current state section) |

`context/decisions/` is written manually when architectural decisions are made.

---

## 8. TradingView Webhooks (Optional)

The API also accepts TradingView alerts at `POST /webhooks/tradingview/alert`.

1. In TradingView, create an alert on any chart.
2. Set the **Webhook URL** to: `http://YOUR_SERVER_IP:8000/webhooks/tradingview/alert`
3. Set the **Message** body to:

```json
{
  "symbol": "{{ticker}}",
  "action": "buy",
  "price": {{close}},
  "strategy": "{{strategy.order.action}}",
  "timeframe": "{{interval}}",
  "passphrase": "YOUR_TRADINGVIEW_WEBHOOK_SECRET"
}
```

Replace `YOUR_TRADINGVIEW_WEBHOOK_SECRET` with the same value in your `.env`.

> For local development, expose port 8000 using [ngrok](https://ngrok.com): `ngrok http 8000`

---

## 9. Run Tests

```bash
source .venv/bin/activate

# Run all tests
pytest tests/ -v

# Run only strategy tests (fast, no network)
pytest tests/strategies/ -v

# Run with coverage report
pytest tests/ --cov=analysis --cov-report=term-missing
```

---

## 9. Switching LLM Providers

Change `LLM_PROVIDER` in `.env` and restart the API:

```env
# Use Gemini Pro (default)
LLM_PROVIDER=gemini
LLM_MODEL=gemini/gemini-1.5-pro

# Use Claude
LLM_PROVIDER=claude
LLM_MODEL=anthropic/claude-3-5-sonnet-20241022

# Use GitHub Models
LLM_PROVIDER=github_models
LLM_MODEL=openai/gpt-4o
```

---

## 10. Switching Data Providers

Start with `yfinance` (free, no setup). Switch to Zerodha Kite for live data:

```env
DATA_PROVIDER=kite
KITE_API_KEY=your_key
KITE_API_SECRET=your_secret
KITE_ACCESS_TOKEN=your_token  # Refresh daily via Kite login flow
```

---

## Project Structure

```
TradingDesk/
├── AGENTS.md                        ← AI brain — read this first (auto-updated)
├── .github/copilot-instructions.md  ← Dev workflow rules (planning-first)
├── ai/
│   ├── context/
│   ├── decisions/
│   ├── learnings/
│   └── symbols/
├── analysis/
│   ├── api/                           ← FastAPI routes + schemas
│   ├── backtest/
│   │   └── engine.py                  ← Walk-forward backtest (all 17 strategies)
│   ├── collation/
│   │   ├── __init__.py                ← Full pipeline orchestrator
│   │   ├── debate.py                  ← Multi-agent Bull/Bear/Facilitator debate
│   │   └── weights.py                 ← Dynamic strategy weights
│   ├── market_intelligence/
│   │   └── fii_dii.py                 ← NSE FII/DII flow analysis
│   ├── multi_timeframe.py             ← 3-screen confluence scoring
│   ├── risk/
│   │   ├── gate.py                    ← Pre-analysis risk gate
│   │   ├── position_sizing.py         ← Fixed fractional / ATR / half-Kelly
│   │   └── stop_loss.py               ← Multi-method stop-loss + trailing stops
│   ├── strategies/                    ← 17 independent strategy evaluators
│   ├── technical/
│   ├── fundamental/
│   └── sector/
├── workflow/
│   ├── orchestrator.py                ← Main pipeline runner (with risk gate)
│   ├── watchlist.py                   ← Watchlist CRUD
│   └── morning_brief.py               ← Pre-market brief (FII/DII + levels)
├── data/
│   ├── providers/
│   │   ├── nse_scraper.py             ← Public NSE options chain (no broker)
│   │   ├── yfinance_provider.py
│   │   └── kite_provider.py
│   ├── models/
│   └── db/
└── dashboard/app.py                   ← Streamlit UI (15 pages)
```

---

## Old Project Structure (archived for reference):

```
TradingDesk/
├── ai/
│   ├── context/
│   │   ├── strategy_performance.json  ← Live strategy weights + win rates
│   │   ├── market_patterns.md         ← LLM-observed patterns
│   │   └── sector_rotation.md         ← Sector phase history
│   ├── decisions/                     ← Dated architecture decision logs
│   ├── learnings/                     ← What worked / what failed
│   └── symbols/SYMBOL/               ← Per-symbol summary + trade history
├── analysis/
│   ├── api/                           ← FastAPI app (routes + schemas)
│   ├── strategies/                    ← 15 independent strategy evaluators
│   ├── technical/                     ← TA indicators (pure pandas/numpy)
│   ├── fundamental/                   ← Fundamental scoring + LLM summary
│   ├── sector/                        ← Sector rotation + cyclical analysis
│   └── collation/                     ← Conviction scorer + dynamic weights
├── workflow/
│   ├── orchestrator.py                ← Main analysis pipeline runner
│   └── watchlist.py                   ← Watchlist CRUD (data/watchlist.json)
├── config/                            ← Pydantic settings + .env.example
├── dashboard/app.py                   ← Streamlit UI (12 pages)
├── data/
│   ├── providers/                     ← yfinance + Zerodha Kite providers
│   ├── models/                        ← SQLAlchemy: TradeLog, WorkflowRun, etc.
│   ├── db/                            ← SQLite session management
│   └── watchlist.json                 ← Editable watchlist (edited via dashboard)
├── reports/YYYY-MM-DD/SYMBOL.json     ← Persisted analysis reports (auto-created)
├── llm/provider.py                    ← LiteLLM abstraction (all LLM calls here)
├── memory/embeddings.py               ← LanceDB RAG store (local, no server)
├── webhooks/tradingview.py            ← TradingView alert receiver
└── tests/                             ← pytest suite
```

---

## The 15 Strategy Evaluators

| # | Strategy | Timeframe |
|---|---|---|
| 1 | Opening Range Breakout (ORB) | Intraday |
| 2 | VWAP Mean Reversion | Intraday |
| 3 | VWAP Trend Follow | Intraday |
| 4 | CPR Breakout | Intraday |
| 5 | NR7 Volatility Breakout | Swing |
| 6 | Supertrend + ADX | Swing |
| 7 | EMA Crossover | Swing |
| 8 | Donchian Channel Breakout | Positional |
| 9 | Bollinger Band Squeeze | Swing |
| 10 | RSI Regime | Swing |
| 11 | MACD Trend Continuation | Positional |
| 12 | Gap and Go | Intraday |
| 13 | OI + Price Breakout | Swing |
| 14 | Pairs Statistical Arb | Swing |
| 15 | Expiry Calendar Effect | Intraday |
| 16 | RSI Divergence | Swing |
| 17 | Fibonacci Retracement | Swing |

---

## Architecture Modules (New)

| Module | Path | Description |
|---|---|---|
| **Risk Gate** | `engine/risk/gate.py` | Pre-analysis hard checks (liquidity, volatility, ADX) |
| **Position Sizing** | `engine/risk/position_sizing.py` | Fixed fractional, ATR-based, half-Kelly |
| **Stop-Loss** | `engine/risk/stop_loss.py` | Structure, ATR, MA, and trailing stops |
| **FII/DII Intelligence** | `engine/market_intelligence/fii_dii.py` | NSE institutional flow analysis |
| **NSE Scraper** | `data/providers/nse_scraper.py` | Public NSE options chain API (no broker needed) |
| **Multi-Agent Debate** | `engine/collation/debate.py` | Bull + Bear + Facilitator LLM debate |
| **Multi-Timeframe** | `engine/technical/multi_timeframe.py` | 3-screen confluence scoring (0–6) |
| **Morning Brief** | `workflow/morning_brief.py` | Pre-market package: snapshot + FII/DII + events |
| **Backtest Engine** | `engine/backtest/engine.py` | Walk-forward simulation across all 17 strategies |

---

## Contribution Rules

- **No direct commits to `main`** — all changes via Pull Requests
- **Plan first** — state what changes, which files, why. Get confirmation before implementing
- **Conventional commits**: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`
- Every new strategy must extend `BaseStrategy` and return `SignalResult.neutral()` on bad data
- All LLM calls go through `llm/provider.py` — never instantiate provider clients directly
- All data access goes through `data/providers/` — never import `yfinance` or `kiteconnect` in analysis code
