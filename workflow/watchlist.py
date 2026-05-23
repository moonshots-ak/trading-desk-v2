from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import structlog

from config.settings import settings

logger = structlog.get_logger(__name__)

_WATCHLIST_PATH = Path(settings.watchlist_path)

_DEFAULT_WATCHLIST: dict[str, Any] = {
    "symbols": [
        {"symbol": "RELIANCE.NS", "name": "Reliance Industries", "sector": "Energy", "added_at": "2026-05-23"},
        {"symbol": "INFY.NS", "name": "Infosys", "sector": "IT", "added_at": "2026-05-23"},
        {"symbol": "HDFCBANK.NS", "name": "HDFC Bank", "sector": "Banking", "added_at": "2026-05-23"},
        {"symbol": "TCS.NS", "name": "TCS", "sector": "IT", "added_at": "2026-05-23"},
        {"symbol": "ICICIBANK.NS", "name": "ICICI Bank", "sector": "Banking", "added_at": "2026-05-23"},
        {"symbol": "SBIN.NS", "name": "State Bank of India", "sector": "Banking", "added_at": "2026-05-23"},
        {"symbol": "BAJFINANCE.NS", "name": "Bajaj Finance", "sector": "NBFC", "added_at": "2026-05-23"},
        {"symbol": "WIPRO.NS", "name": "Wipro", "sector": "IT", "added_at": "2026-05-23"},
        {"symbol": "SUNPHARMA.NS", "name": "Sun Pharma", "sector": "Pharma", "added_at": "2026-05-23"},
        {"symbol": "MARUTI.NS", "name": "Maruti Suzuki", "sector": "Auto", "added_at": "2026-05-23"},
    ]
}


def load_watchlist() -> dict[str, Any]:
    """Load watchlist from disk; create default if missing."""
    if not _WATCHLIST_PATH.exists():
        _WATCHLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
        _WATCHLIST_PATH.write_text(json.dumps(_DEFAULT_WATCHLIST, indent=2))
        return _DEFAULT_WATCHLIST

    try:
        return json.loads(_WATCHLIST_PATH.read_text())
    except Exception as exc:
        logger.warning("watchlist.load_failed", error=str(exc))
        return _DEFAULT_WATCHLIST


def save_watchlist(data: dict[str, Any]) -> None:
    """Persist watchlist to disk."""
    _WATCHLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    _WATCHLIST_PATH.write_text(json.dumps(data, indent=2))
    logger.info("watchlist.saved", count=len(data.get("symbols", [])))


def add_symbol(symbol: str, name: str = "", sector: str = "") -> dict[str, Any]:
    """Add a symbol to the watchlist. No-op if already present."""
    symbol = symbol.strip().upper()
    wl = load_watchlist()
    existing = {item["symbol"] for item in wl["symbols"]}
    if symbol in existing:
        return wl

    wl["symbols"].append({
        "symbol": symbol,
        "name": name,
        "sector": sector,
        "added_at": datetime.now().strftime("%Y-%m-%d"),
    })
    save_watchlist(wl)
    return wl


def remove_symbol(symbol: str) -> dict[str, Any]:
    """Remove a symbol from the watchlist."""
    symbol = symbol.strip().upper()
    wl = load_watchlist()
    wl["symbols"] = [item for item in wl["symbols"] if item["symbol"] != symbol]
    save_watchlist(wl)
    return wl


def replace_watchlist(symbols: list[dict[str, Any]]) -> dict[str, Any]:
    """Replace the entire watchlist with a new list."""
    wl = {"symbols": symbols}
    save_watchlist(wl)
    return wl
