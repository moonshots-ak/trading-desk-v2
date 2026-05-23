from __future__ import annotations

import structlog

from analysis.api.schemas import SectorResponse

logger = structlog.get_logger(__name__)

# Sector ETF proxies on NSE (used for momentum calculation)
SECTOR_ETFS: dict[str, str] = {
    "Banking": "NIFTYBANK.NS",
    "IT": "NIFTYIT.NS",
    "Pharma": "NIFTYPHARMA.NS",
    "Auto": "NIFTYAUTO.NS",
    "FMCG": "NIFTYFMCG.NS",
    "Metal": "NIFTYMETAL.NS",
    "Energy": "NIFTYENERGY.NS",
    "Realty": "NIFTYREALTY.NS",
    "Infra": "NIFTYINFRA.NS",
    "Media": "NIFTYMEDIA.NS",
}


async def evaluate_sector(sector: str) -> SectorResponse:
    """
    Analyse a sector's cyclical phase and momentum.
    Uses yfinance sector ETF data and an LLM to synthesize the outlook.
    """
    from data.providers import get_provider
    from llm import complete_json
    from llm.prompts import SECTOR_ANALYSIS_SYSTEM
    import json

    etf_symbol = SECTOR_ETFS.get(sector, f"NIFTY{sector.upper()}.NS")
    provider = get_provider()

    # Fetch 1-year daily data for the sector ETF
    df = await provider.get_ohlcv(symbol=etf_symbol, interval="1d", period="1y")

    if df.empty:
        logger.warning("sector.no_data", sector=sector, etf=etf_symbol)
        return SectorResponse(
            sector=sector,
            phase="Unknown",
            momentum="Neutral",
            top_picks=[],
            avoid=[],
            llm_summary=f"No data available for sector ETF {etf_symbol}.",
        )

    # Compute simple momentum metrics
    returns_1m = (df["close"].iloc[-1] / df["close"].iloc[-21] - 1) * 100 if len(df) > 21 else 0
    returns_3m = (df["close"].iloc[-1] / df["close"].iloc[-63] - 1) * 100 if len(df) > 63 else 0
    returns_6m = (df["close"].iloc[-1] / df["close"].iloc[-126] - 1) * 100 if len(df) > 126 else 0
    current = df["close"].iloc[-1]
    high_52w = df["high"].tail(252).max()
    low_52w = df["low"].tail(252).min()
    pct_from_high = (current / high_52w - 1) * 100

    metrics = {
        "sector": sector,
        "returns_1m_pct": round(returns_1m, 2),
        "returns_3m_pct": round(returns_3m, 2),
        "returns_6m_pct": round(returns_6m, 2),
        "pct_from_52w_high": round(pct_from_high, 2),
        "52w_high": round(high_52w, 2),
        "52w_low": round(low_52w, 2),
    }

    prompt = (
        f"Analyse the following sector performance metrics for the Indian {sector} sector.\n"
        f"Determine: cyclical phase (Expansion/Peak/Contraction/Recovery), momentum (Bullish/Bearish/Neutral),\n"
        f"top 3 stock picks from this sector, and stocks to avoid.\n\n"
        f"Metrics:\n{json.dumps(metrics, indent=2)}\n\n"
        f'Return JSON: {{"phase": "...", "momentum": "...", "top_picks": [...], "avoid": [...], "summary": "..."}}'
    )

    try:
        response = await complete_json(prompt=prompt, system=SECTOR_ANALYSIS_SYSTEM)
        data = json.loads(response)
        return SectorResponse(
            sector=sector,
            phase=data.get("phase", "Unknown"),
            momentum=data.get("momentum", "Neutral"),
            top_picks=data.get("top_picks", []),
            avoid=data.get("avoid", []),
            llm_summary=data.get("summary", ""),
        )
    except Exception as exc:
        logger.warning("sector.llm_error", sector=sector, error=str(exc))
        momentum = "Bullish" if returns_3m > 5 else ("Bearish" if returns_3m < -5 else "Neutral")
        return SectorResponse(
            sector=sector,
            phase="Unknown",
            momentum=momentum,
            top_picks=[],
            avoid=[],
            llm_summary=f"3M return: {returns_3m:.1f}%. 1M: {returns_1m:.1f}%. LLM summary unavailable.",
        )
