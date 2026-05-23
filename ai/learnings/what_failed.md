# What Failed

> Append here when a signal pattern produces consistent losses or false breakouts.
> Helps the system avoid known failure modes.

---

## Known Failure Modes

- **OI + Price Breakout on illiquid stocks**: Open interest data from yfinance is unreliable for small-cap NSE stocks. Signals can be spurious. Use only for Nifty 50 / large-cap F&O stocks.
- **Pairs Statistical Arb without sector validation**: Only meaningful for stocks in the same sector. Cross-sector pairs produce noise.
- **ORB on low-volume days**: Opening range breakout signals on pre-holiday or expiry-week low-volume sessions are unreliable.

---

## Failure Log

| Date | Pattern | Symbol | Expected | Actual | Lesson |
|---|---|---|---|---|---|
| — | — | — | — | — | — |
