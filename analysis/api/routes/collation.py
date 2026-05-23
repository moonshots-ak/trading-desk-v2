from __future__ import annotations

from fastapi import APIRouter, HTTPException

from analysis.api.schemas import CollationRequest, CollationResponse

router = APIRouter(prefix="/collation", tags=["collation"])


@router.post("/report", response_model=CollationResponse)
async def generate_full_report(req: CollationRequest) -> CollationResponse:
    """
    Generate a full institutional-quality analysis report for a symbol.

    Aggregates signals from all 15 strategies, technical analysis,
    fundamental analysis, and sector analysis into a single conviction-rated report.
    """
    from analysis.collation import generate_report

    try:
        return await generate_report(req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
