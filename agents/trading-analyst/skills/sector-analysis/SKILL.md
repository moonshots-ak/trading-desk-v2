---
name: sector-analysis
description: >
  Analyse Indian market sectors for cyclical phase, rotation, and momentum.
  Use when a user asks about a sector outlook, rotation opportunities, or cyclical trends.
tools:
  - exec
triggers:
  - "sector"
  - "banking sector"
  - "IT sector"
  - "rotation"
  - "cyclical"
  - "which sector"
applyTo: "**"
---

# Sector Analysis Skill

## When to use
- User asks: "how is banking sector doing?", "/sector IT", "which sector to invest in?"
- User asks about cyclical rotations or macro-to-sector linkages

## Indian Sector Coverage

| Sector | NSE ETF Proxy |
|--------|---------------|
| Banking | NIFTYBANK |
| IT | NIFTYIT |
| Pharma | NIFTYPHARMA |
| Auto | NIFTYAUTO |
| FMCG | NIFTYFMCG |
| Metal | NIFTYMETAL |
| Energy | NIFTYENERGY |
| Realty | NIFTYREALTY |

## Cyclical Phase Model

```
Recovery → Expansion → Peak → Contraction → Recovery
    ↑                                            |
    └────────────────────────────────────────────┘
```

## How to use

```bash
curl -s -X POST http://localhost:8000/api/v1/sector/analyze \
  -H "Content-Type: application/json" \
  -d '{"sector": "Banking"}'
```

## Response Format

```
🏦 Banking Sector — Analysis

📊 Phase: Expansion
📈 Momentum: Bullish

🌟 Top Picks:
• HDFCBANK.NS
• ICICIBANK.NS
• KOTAKBANK.NS

⚠️ Avoid:
• Smaller PSU banks

💡 Outlook: [LLM summary]
```

## Indian Market Context
- RBI rate decisions (MPC meetings) significantly impact Banking sector
- Monsoon affects FMCG and Auto demand
- USD/INR impacts IT sector margins
- Oil prices affect Auto, Energy sectors
