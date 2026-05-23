# TradingDesk — GitHub Copilot Instructions

## Project Overview
AI-driven Indian Stock Market analysis hub. Orchestrated by OpenClaw (Telegram + scheduling + multi-LLM), powered by a Python FastAPI analysis engine with 15 strategy evaluators, RAG-based memory, and a Streamlit dashboard.

## Non-Negotiable Workflow Rules

### Planning First — ALWAYS
1. **Never implement directly.** Always present a plan and wait for user confirmation.
2. When adding a feature, first state: what changes, which files, why.
3. For bugfixes: state root cause, affected files, fix approach. Get confirmation, then implement.
4. No direct commits to `main`. All changes via PRs with descriptive titles.

### Commit Convention
Use Conventional Commits: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`
Example: `feat(strategies): add CPR breakout strategy evaluator`

---

## Architecture — Know This Before Suggesting Code

```
OpenClaw (Node.js gateway)  ──HTTP──►  FastAPI Analysis Engine (Python :8000)
     │ Telegram ↔              │             ├── analysis/strategies/   (15 evaluators)
     │ LiteLLM multi-LLM       │             ├── analysis/technical/
     │ Cron scheduling         │             ├── analysis/fundamental/
     └─────────────────────────┘             ├── analysis/sector/
                                             ├── analysis/collation/
ChromaDB (:8001) ◄─────────────────────────────── memory/
Streamlit (:8501) ◄──────────────── dashboard/
```

### Key Folders

| Path | Purpose |
|---|---|
| `analysis/strategies/` | 15 independent strategy evaluators. Each in its own file. |
| `analysis/api/` | FastAPI app. Routes proxy to strategy/technical/fundamental modules. |
| `llm/` | LiteLLM abstraction. ALL LLM calls go through `llm/provider.py`. |
| `data/providers/` | Market data. All data access goes through `BaseProvider`. |
| `memory/` | ChromaDB RAG. Past reports stored as embeddings. |
| `agents/` | OpenClaw agent definitions + SKILL.md files. |
| `config/` | Pydantic settings. Read from `.env`. Never hardcode secrets. |
| `dashboard/` | Streamlit UI. Reads from the FastAPI. |

---

## Coding Standards

### Python
- Python 3.11+. Use type hints on all function signatures.
- `pydantic` models for all request/response schemas.
- `structlog` for logging. No `print()` in non-scripts.
- Async FastAPI routes where I/O is involved.
- Configuration: read from `config.settings`, never `os.environ` directly.
- No inline secrets. All secrets via `.env` → `settings`.

### LLM Calls
```python
# ✅ Correct
from llm.provider import get_llm
llm = get_llm()
response = llm.complete(prompt)

# ❌ Wrong — never instantiate LLM clients directly
import google.generativeai as genai  # not here
```

### Strategy Evaluators
Every strategy must:
1. Extend `BaseStrategy` from `analysis/strategies/base_strategy.py`
2. Return a `SignalResult` (never raise on bad data — return `SignalResult.neutral()`)
3. Live in its own file under `analysis/strategies/`
4. Have no side effects (pure functions over DataFrames)
5. Be independently unit-testable

```python
# Strategy contract
class MyStrategy(BaseStrategy):
    name = "My Strategy Name"
    timeframe = "swing"   # intraday | swing | positional | long_term

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        ...
```

### Data Access
```python
# ✅ Correct
from data.providers import get_provider
provider = get_provider()
df = await provider.get_ohlcv(symbol="RELIANCE.NS", interval="1d", period="1y")

# ❌ Wrong
import yfinance as yf  # not in analysis code
yf.download(...)
```

---

## Adding a New Strategy — Checklist
1. Create `analysis/strategies/<strategy_name>.py` extending `BaseStrategy`
2. Register in `analysis/strategies/__init__.py` strategy registry
3. Add route to `analysis/api/routes/strategies.py`
4. Add a doc in `docs/strategies/<strategy_name>.md` (rationale, params, signals)
5. Add tests in `tests/strategies/test_<strategy_name>.py`
6. Update collation weights in `analysis/collation/weights.py`

## Adding a New LLM Provider
1. Add provider key/model to `config/settings.py` and `config/.env.example`
2. Add LiteLLM model string mapping in `llm/provider.py`
3. Document in `llm/README.md`

## Adding a New Data Provider
1. Create `data/providers/<name>_provider.py` implementing `BaseProvider`
2. Register in `data/providers/__init__.py`
3. Add credentials to `config/settings.py` and `config/.env.example`

---

## Indian Market Specifics
- NSE symbol suffix: `.NS` (e.g., `RELIANCE.NS`, `NIFTY50.NS`)
- BSE symbol suffix: `.BO`
- Market hours: 09:15–15:30 IST (UTC+5:30)
- Use `pandas-ta` for technical indicators — no TA-Lib (avoids C build issues)
- F&O expiry: last Thursday of the month

## Security
- Never log API keys or access tokens
- Validate and sanitize all webhook payloads (TradingView + Telegram)
- Use `TRADINGVIEW_WEBHOOK_SECRET` to verify webhook authenticity
- SQLAlchemy ORM only — no raw SQL string formatting
