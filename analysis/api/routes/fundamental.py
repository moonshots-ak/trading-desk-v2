from __future__ import annotations

from fastapi import APIRouter, HTTPException

from analysis.api.schemas import FundamentalRequest, FundamentalResponse
from data.providers import get_provider

router = APIRouter(prefix="/fundamental", tags=["fundamental"])


@router.post("/analyze", response_model=FundamentalResponse)
async def analyze_fundamental(req: FundamentalRequest) -> FundamentalResponse:
    """Fetch fundamental data and produce an LLM-generated analysis summary."""
    from analysis.fundamental import summarize_fundamentals

    provider = get_provider()
    fundamentals = await provider.get_fundamentals(symbol=req.symbol)

    if not any(v for v in fundamentals.values() if v is not None):
        raise HTTPException(
            status_code=404,
            detail=f"No fundamental data found for symbol: {req.symbol}",
        )

    llm_summary = await summarize_fundamentals(req.symbol, fundamentals)

    return FundamentalResponse(
        symbol=req.symbol,
        data=fundamentals,
        llm_summary=llm_summary,
    )
