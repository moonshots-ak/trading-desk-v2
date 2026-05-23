---
name: strategy-evaluation
description: >
  Evaluate Indian stocks against 15 proven trading strategies and present a signal matrix.
  Use when a user wants to know if a stock passes strategy tests for trading.
tools:
  - exec
triggers:
  - "strategy"
  - "strategies"
  - "should I trade"
  - "is it a good buy"
  - "signal matrix"
  - "evaluate"
applyTo: "**"
---

# Strategy Evaluation Skill

## When to use
- User asks: "evaluate INFY", "run strategies on HDFCBANK", "should I trade TCS today?"
- User wants to know how many strategies confirm a signal

## The 15 Strategies

| # | Strategy | Timeframe |
|---|----------|-----------|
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

## How to use

```bash
# Run all 15 strategies
curl -s -X POST http://localhost:8000/api/v1/strategies/all \
  -H "Content-Type: application/json" \
  -d '{"symbol": "SYMBOL.NS", "interval": "1d", "period": "1y"}'
```

## Response Format

```
🎯 HDFC Bank — Strategy Matrix

✅ BUY signals: 9/15
❌ SELL signals: 2/15
⏸️ HOLD/NEUTRAL: 4/15

Top BUY confirmations:
• Supertrend + ADX ✅ (0.80)
• EMA Crossover ✅ (0.70)
• MACD Trend Continuation ✅ (0.75)

Overall conviction: MEDIUM-HIGH
```

## Rules
- Only recommend trading if ≥ 7 strategies confirm the signal
- Always mention the timeframe context (intraday vs swing vs positional)
- Highlight the strongest and weakest signals
