"""
data/providers/nse_scraper.py
──────────────────────────────
NSE public API scraper — options chain data without a broker.

Uses the NSE India website JSON endpoints (no auth required):
  - Index options:  /api/option-chain-indices?symbol=NIFTY
  - Equity options: /api/option-chain-equities?symbol=RELIANCE

These endpoints require a session cookie obtained by visiting the homepage first.
Session is reused across calls.

Limitations:
  - Available during/shortly after market hours (NSE returns empty outside hours)
  - Rate-limited — not for high-frequency polling
  - 5–15 min delay during peak load

Usage:
    from data.providers.nse_scraper import get_options_chain, is_available

    chain = get_options_chain("NIFTY")
    chain = get_options_chain("RELIANCE", expiry="2026-05-29")
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


_NSE_BASE = "https://www.nseindia.com"
_NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer": "https://www.nseindia.com/option-chain",
}

_INDEX_UNDERLYINGS = frozenset({
    "NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY",
    "NIFTYNXT50", "SENSEX", "BANKEX",
})

_session = None


# ── Data model ────────────────────────────────────────────────────────────────

@dataclass
class OptionsContract:
    """Single option leg from the NSE chain."""
    symbol: str               # e.g. "NIFTY26MAY24500CE"
    underlying: str           # "NIFTY"
    expiry: str               # ISO date "2026-05-29"
    strike: float
    option_type: str          # "CE" | "PE"
    last_price: float
    open_interest: int
    oi_change: int            # change in OI vs previous session
    volume: int
    iv: float                 # implied volatility %
    delta: float = 0.0        # populated if available
    bid: float = 0.0
    ask: float = 0.0


@dataclass
class OptionsChain:
    """Full option chain for an underlying + expiry."""
    underlying: str
    expiry: str | None        # None = all expiries combined
    spot_price: float
    contracts: list[OptionsContract] = field(default_factory=list)
    fetched_at: str = ""

    # Derived metrics (populated by compute_metrics())
    pcr_oi: float = 0.0       # Put/Call OI ratio
    max_pain: float = 0.0     # Max pain strike
    total_call_oi: int = 0
    total_put_oi: int = 0


# ── Public API ────────────────────────────────────────────────────────────────

def get_options_chain(
    underlying: str,
    expiry: Optional[str] = None,   # ISO date "2026-05-29" or None for all
) -> OptionsChain:
    """
    Fetch the options chain for `underlying` from NSE.

    Args:
        underlying: Index (NIFTY, BANKNIFTY) or equity symbol (RELIANCE, not .NS)
        expiry: ISO date to filter, or None for all expiries

    Returns:
        OptionsChain with computed PCR/max-pain metrics.
    """
    raw = _fetch_nse_chain(underlying)
    contracts = _parse_chain(raw, underlying, expiry)
    spot = _extract_spot(raw, underlying)
    chain = OptionsChain(
        underlying=underlying.upper(),
        expiry=expiry,
        spot_price=spot,
        contracts=contracts,
        fetched_at=datetime.utcnow().isoformat(),
    )
    _compute_metrics(chain)
    return chain


def is_available() -> bool:
    """Return True if NSE API is reachable."""
    try:
        import requests
        resp = requests.get(_NSE_BASE, timeout=5, headers=_NSE_HEADERS)
        return resp.status_code == 200
    except Exception:
        return False


# ── Internal helpers ──────────────────────────────────────────────────────────

def _get_session():
    """Return a requests.Session with primed NSE cookies."""
    global _session
    import requests

    if _session is None:
        _session = requests.Session()
        _session.headers.update(_NSE_HEADERS)
        try:
            _session.get(_NSE_BASE, timeout=5)
        except Exception:
            pass
    return _session


def _fetch_nse_chain(underlying: str) -> dict:
    """Fetch raw NSE option chain JSON."""
    session = _get_session()
    sym = underlying.upper().replace(".NS", "").replace(".BO", "")
    is_index = sym in _INDEX_UNDERLYINGS

    if is_index:
        url = f"{_NSE_BASE}/api/option-chain-indices?symbol={sym}"
    else:
        url = f"{_NSE_BASE}/api/option-chain-equities?symbol={sym}"

    resp = session.get(url, timeout=10)
    resp.raise_for_status()
    return resp.json()


def _nse_expiry_to_iso(nse_date: str) -> str:
    """Convert NSE expiry "29-May-2026" to ISO "2026-05-29"."""
    try:
        return datetime.strptime(nse_date, "%d-%b-%Y").strftime("%Y-%m-%d")
    except Exception:
        return nse_date


def _extract_spot(raw: dict, underlying: str) -> float:
    """Extract spot price from NSE chain data."""
    try:
        return float(raw["records"]["underlyingValue"])
    except Exception:
        return 0.0


def _parse_chain(
    raw: dict,
    underlying: str,
    expiry_filter: Optional[str],
) -> list[OptionsContract]:
    """Parse NSE API response into OptionsContract objects."""
    contracts: list[OptionsContract] = []
    records = raw.get("records", {})
    data = records.get("data", [])

    for row in data:
        strike = float(row.get("strikePrice", 0))
        nse_expiry = row.get("expiryDate", "")
        iso_expiry = _nse_expiry_to_iso(nse_expiry)

        if expiry_filter and iso_expiry != expiry_filter:
            continue

        for opt_type in ("CE", "PE"):
            leg = row.get(opt_type)
            if not leg:
                continue

            sym = f"{underlying.upper()}{iso_expiry.replace('-', '')}{int(strike)}{opt_type}"
            contracts.append(OptionsContract(
                symbol=sym,
                underlying=underlying.upper(),
                expiry=iso_expiry,
                strike=strike,
                option_type=opt_type,
                last_price=float(leg.get("lastPrice", 0) or 0),
                open_interest=int(leg.get("openInterest", 0) or 0),
                oi_change=int(leg.get("changeinOpenInterest", 0) or 0),
                volume=int(leg.get("totalTradedVolume", 0) or 0),
                iv=float(leg.get("impliedVolatility", 0) or 0),
                bid=float(leg.get("bidprice", 0) or 0),
                ask=float(leg.get("askPrice", 0) or 0),
            ))

    return contracts


def _compute_metrics(chain: OptionsChain) -> None:
    """Compute PCR OI, total OI, and max pain in-place."""
    call_oi_by_strike: dict[float, int] = {}
    put_oi_by_strike: dict[float, int] = {}

    for c in chain.contracts:
        if c.option_type == "CE":
            call_oi_by_strike[c.strike] = call_oi_by_strike.get(c.strike, 0) + c.open_interest
            chain.total_call_oi += c.open_interest
        else:
            put_oi_by_strike[c.strike] = put_oi_by_strike.get(c.strike, 0) + c.open_interest
            chain.total_put_oi += c.open_interest

    # PCR OI
    if chain.total_call_oi > 0:
        chain.pcr_oi = round(chain.total_put_oi / chain.total_call_oi, 3)

    # Max pain: strike where total option value (calls + puts) is minimised for holders
    all_strikes = sorted(set(list(call_oi_by_strike.keys()) + list(put_oi_by_strike.keys())))
    min_pain = float("inf")
    for strike in all_strikes:
        pain = sum(
            max(0, s - strike) * call_oi_by_strike.get(s, 0)
            + max(0, strike - s) * put_oi_by_strike.get(s, 0)
            for s in all_strikes
        )
        if pain < min_pain:
            min_pain = pain
            chain.max_pain = strike
