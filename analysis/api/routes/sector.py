from __future__ import annotations

from fastapi import APIRouter

from analysis.api.schemas import SectorRequest, SectorResponse

router = APIRouter(prefix="/sector", tags=["sector"])


@router.post("/analyze", response_model=SectorResponse)
async def analyze_sector(req: SectorRequest) -> SectorResponse:
    """Analyse a sector's cyclical phase, momentum, and rotation outlook."""
    from analysis.sector import evaluate_sector

    return await evaluate_sector(req.sector)
