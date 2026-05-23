from __future__ import annotations

from fastapi import APIRouter, HTTPException

from analysis.api.schemas import StrategyRequest, AllStrategiesResponse, SignalResult
from data.providers import get_provider

router = APIRouter(prefix="/strategies", tags=["strategies"])


@router.post("/all", response_model=AllStrategiesResponse)
async def evaluate_all_strategies(req: StrategyRequest) -> AllStrategiesResponse:
    """Run all 15 strategy evaluators against a symbol and return their signals."""
    from analysis.strategies import STRATEGY_REGISTRY

    provider = get_provider()
    df = await provider.get_ohlcv(symbol=req.symbol, interval=req.interval, period=req.period)

    if df.empty:
        raise HTTPException(status_code=404, detail=f"No data found for symbol: {req.symbol}")

    signals: list[SignalResult] = []
    for strategy_cls in STRATEGY_REGISTRY:
        strategy = strategy_cls()
        result = strategy.evaluate(symbol=req.symbol, data=df)
        signals.append(result)

    return AllStrategiesResponse(symbol=req.symbol, signals=signals)


@router.post("/{strategy_name}", response_model=SignalResult)
async def evaluate_single_strategy(strategy_name: str, req: StrategyRequest) -> SignalResult:
    """Run a single named strategy evaluator."""
    from analysis.strategies import STRATEGY_REGISTRY

    strategy_map = {s.name.lower().replace(" ", "_"): s for s in STRATEGY_REGISTRY}
    key = strategy_name.lower().replace("-", "_")

    if key not in strategy_map:
        raise HTTPException(
            status_code=404,
            detail=f"Strategy '{strategy_name}' not found. "
                   f"Available: {list(strategy_map.keys())}",
        )

    provider = get_provider()
    df = await provider.get_ohlcv(symbol=req.symbol, interval=req.interval, period=req.period)

    if df.empty:
        raise HTTPException(status_code=404, detail=f"No data found for symbol: {req.symbol}")

    strategy = strategy_map[key]()
    return strategy.evaluate(symbol=req.symbol, data=df)
