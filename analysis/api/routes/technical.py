from __future__ import annotations

from fastapi import APIRouter, HTTPException

from analysis.api.schemas import TechnicalRequest, TechnicalResponse
from data.providers import get_provider

router = APIRouter(prefix="/technical", tags=["technical"])


@router.post("/analyze", response_model=TechnicalResponse)
async def analyze_technical(req: TechnicalRequest) -> TechnicalResponse:
    """Compute technical indicators and produce a summary signal for a symbol."""
    from analysis.technical import compute_indicators, summarize

    provider = get_provider()
    df = await provider.get_ohlcv(symbol=req.symbol, interval=req.interval, period=req.period)

    if df.empty:
        raise HTTPException(status_code=404, detail=f"No data found for symbol: {req.symbol}")

    indicators = compute_indicators(df)
    summary, signal = await summarize(req.symbol, indicators)

    return TechnicalResponse(
        symbol=req.symbol,
        interval=req.interval,
        indicators=indicators,
        summary=summary,
        signal=signal,
    )
