from __future__ import annotations

from engine.strategies.base_strategy import BaseStrategy
from engine.strategies.bollinger_squeeze import BollingerSqueezeStrategy
from engine.strategies.cpr_breakout import CPRBreakoutStrategy
from engine.strategies.donchian_channel import DonchianChannelStrategy
from engine.strategies.ema_crossover import EMACrossoverStrategy
from engine.strategies.expiry_calendar import ExpiryCalendarStrategy
from engine.strategies.fibonacci_retracement import FibonacciRetracementStrategy
from engine.strategies.gap_and_go import GapAndGoStrategy
from engine.strategies.macd_continuation import MACDContinuationStrategy
from engine.strategies.nr7_breakout import NR7BreakoutStrategy
from engine.strategies.oi_breakout import OIBreakoutStrategy
from engine.strategies.orb import ORBStrategy
from engine.strategies.pairs_arb import PairsArbStrategy
from engine.strategies.rsi_divergence import RSIDivergenceStrategy
from engine.strategies.rsi_regime import RSIRegimeStrategy
from engine.strategies.supertrend_adx import SupertrendADXStrategy
from engine.strategies.vwap_reversion import VWAPReversionStrategy
from engine.strategies.vwap_trend import VWAPTrendStrategy

# ── Strategy Registry ─────────────────────────────────────────────────────────
# All strategy evaluators registered here.
# To add a new strategy: import it and append to STRATEGY_REGISTRY.
# Do NOT remove existing strategies — deprecate them instead.

STRATEGY_REGISTRY: list[type[BaseStrategy]] = [
    ORBStrategy,
    VWAPReversionStrategy,
    VWAPTrendStrategy,
    CPRBreakoutStrategy,
    NR7BreakoutStrategy,
    SupertrendADXStrategy,
    EMACrossoverStrategy,
    DonchianChannelStrategy,
    BollingerSqueezeStrategy,
    RSIRegimeStrategy,
    MACDContinuationStrategy,
    GapAndGoStrategy,
    OIBreakoutStrategy,
    PairsArbStrategy,
    ExpiryCalendarStrategy,
    # ── New strategies (Round 1) ────────────────────────────────────────────
    RSIDivergenceStrategy,
    FibonacciRetracementStrategy,
]

__all__ = [
    "BaseStrategy",
    "STRATEGY_REGISTRY",
    "ORBStrategy",
    "VWAPReversionStrategy",
    "VWAPTrendStrategy",
    "CPRBreakoutStrategy",
    "NR7BreakoutStrategy",
    "SupertrendADXStrategy",
    "EMACrossoverStrategy",
    "DonchianChannelStrategy",
    "BollingerSqueezeStrategy",
    "RSIRegimeStrategy",
    "MACDContinuationStrategy",
    "GapAndGoStrategy",
    "OIBreakoutStrategy",
    "PairsArbStrategy",
    "ExpiryCalendarStrategy",
    "RSIDivergenceStrategy",
    "FibonacciRetracementStrategy",
]
