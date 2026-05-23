---
name: market-analysis
description: >
  Fetch market quotes, OHLCV data, and run technical analysis on Indian stocks.
  Use this skill when a user asks about a stock's current price, chart, or technical indicators.
tools:
  - exec
triggers:
  - "analyze"
  - "price of"
  - "chart"
  - "technical"
  - "indicators"
  - "what is"
applyTo: "**"
---

# Market Analysis Skill

## When to use
- User asks: "analyze RELIANCE", "/analyze RELIANCE.NS", "what's the price of TCS"
- User wants technical indicators: RSI, MACD, Bollinger Bands, etc.
- User wants to see a chart summary

## How to use

1. Extract the stock symbol from the user's message.
2. Ensure the symbol has the correct suffix:
   - NSE stocks → append `.NS` if not present (e.g., RELIANCE → RELIANCE.NS)
   - BSE stocks → use `.BO`
3. Call the analysis API:

```bash
# Get technical analysis
curl -s -X POST http://localhost:8000/api/v1/technical/analyze \
  -H "Content-Type: application/json" \
  -d '{"symbol": "SYMBOL.NS", "interval": "1d", "period": "6mo"}'
```

4. Parse the JSON response and format it for Telegram:
   - Show: Last close, RSI, EMA trend, signal
   - Use emojis: 📈 for BUY, 📉 for SELL, ➡️ for HOLD

## Example Response Format

```
📊 RELIANCE.NS — Technical Analysis

💰 Close: ₹2,850.45
📈 Signal: BUY (Bullish)
📉 RSI: 58.3 (Neutral momentum)
📊 EMA: Price above EMA50 ✅

Key levels:
• Support: ₹2,780 (EMA20)
• Resistance: ₹2,920 (52W High)
```

## Error Handling
- If API is down: "Analysis engine is starting up. Try again in 30 seconds."
- If symbol not found: "Symbol not found. Try with .NS suffix (e.g., RELIANCE.NS)"
