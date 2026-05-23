from __future__ import annotations

from analysis.strategies.base_strategy import BaseStrategy
from analysis.strategies.bollinger_squeeze import BollingerSqueezeStrategy
from analysis.strategies.cpr_breakout import CPRBreakoutStrategy
from analysis.strategies.donchian_channel import DonchianChannelStrategy
from analysis.strategies.ema_crossover import EMACrossoverStrategy
from analysis.strategies.expiry_calendar import ExpiryCalendarStrategy
from analysis.strategies.fibonacci_retracement import FibonacciRetracementStrategy
from analysis.strategies.gap_and_go import GapAndGoStrategy
from analysis.strategies.macd_continuation import MACDContinuationStrategy
from analysis.strategies.nr7_breakout import NR7BreakoutStrategy
from analysis.strategies.oi_breakout import OIBreakoutStrategy
from analysis.strategies.orb import ORBStrategy
from analysis.strategies.pairs_arb import PairsArbStrategy
from analysis.strategies.rsi_divergence import RSIDivergenceStrategy
from analysis.strategies.rsi_regime import RSIRegimeStrategy
from analysis.strategies.supertrend_adx import SupertrendADXStrategy
from analysis.strategies.vwap_reversion import VWAPReversionStrategy
from analysis.strategies.vwap_trend import VWAPTrendStrategy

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
