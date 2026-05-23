---
name: report-generation
description: >
  Generate institutional-quality full analysis reports combining technical, fundamental,
  sector analysis and all 15 strategy signals. Use for comprehensive stock coverage.
tools:
  - exec
triggers:
  - "full report"
  - "generate report"
  - "/report"
  - "detailed analysis"
  - "should I invest"
  - "initiation"
applyTo: "**"
---

# Report Generation Skill

## When to use
- User asks: "/report RELIANCE", "give me full analysis of TCS", "should I invest in INFY?"
- User wants institutional-level research

## How to use

```bash
# Generate full report (may take 30-60 seconds)
curl -s -X POST http://localhost:8000/api/v1/collation/report \
  -H "Content-Type: application/json" \
  -d '{
    "symbol": "SYMBOL.NS",
    "timeframes": ["swing", "positional"],
    "include_fundamental": true,
    "include_sector": true
  }'
```

## Report Structure

A complete report includes:
1. **Executive Summary** — Signal, conviction, target, stop-loss
2. **Investment Thesis** — 3–5 bullet points
3. **Strategy Matrix** — All 15 signals with strength
4. **Technical Analysis** — Key indicators and levels
5. **Fundamental Analysis** — Valuation, quality metrics
6. **Sector Analysis** — Phase and momentum
7. **Risk Factors** — Key downside risks

## Telegram Delivery Format

For Telegram (character limit), send a condensed summary:

```
📋 FULL REPORT: RELIANCE.NS

🎯 Signal: BUY | Conviction: HIGH
💰 Target: ₹3,200 | Stop: ₹2,680
⏰ Timeframe: Positional (4–8 weeks)

📊 Strategy: 11/15 BUY | 2/15 SELL
📈 Technical: Bullish (RSI 58, Above EMA200)
💼 Fundamental: Strong (ROE 15%, P/E 22x)
🏭 Sector: Oil & Gas — Expansion phase

⚠️ Risks: Oil price volatility, JNPT expansion costs

[Full report available on dashboard: http://localhost:8501]
```

## Rules
- Always include target and stop-loss (2× ATR and 1.5× ATR)
- Conviction is HIGH only if ≥ 9/15 strategies agree
- Never give percentage return predictions
- Always include at least 2 risk factors
