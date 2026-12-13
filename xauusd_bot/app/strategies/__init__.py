"""The 20 strategies. Each one lives in its own module."""
from .base import Strategy
from .s01_smart_money import SmartMoneyConcepts
from .s02_ict import ICTConcepts
from .s03_order_block import OrderBlock
from .s04_fvg import FairValueGap
from .s05_bos import BreakOfStructure
from .s06_choch import ChangeOfCharacter
from .s07_liquidity_sweep import LiquiditySweep
from .s08_support_resistance import SupportResistance
from .s09_supply_demand import SupplyDemand
from .s10_ema import EMATrend
from .s11_rsi_divergence import RSIDivergence
from .s12_macd import MACDStrategy
from .s13_fibonacci import FibonacciRetracement
from .s14_vwap import VWAPStrategy
from .s15_bollinger import BollingerBands
from .s16_atr_volatility import ATRVolatility
from .s17_trendline_breakout import TrendlineBreakout
from .s18_breakout_retest import BreakoutRetest
from .s19_candlestick import CandlestickPatterns
from .s20_mtf_confirmation import MTFConfirmation

STRATEGY_CLASSES = [
    SmartMoneyConcepts, ICTConcepts, OrderBlock, FairValueGap, BreakOfStructure, ChangeOfCharacter,
    LiquiditySweep, SupportResistance, SupplyDemand, EMATrend, RSIDivergence, MACDStrategy,
    FibonacciRetracement, VWAPStrategy, BollingerBands, ATRVolatility, TrendlineBreakout,
    BreakoutRetest, CandlestickPatterns, MTFConfirmation,
]


def build_strategies(enabled: set[str] | None = None) -> list[Strategy]:
    out = [cls() for cls in STRATEGY_CLASSES]
    if enabled is not None:
        out = [s for s in out if s.key in enabled]
    return out


__all__ = ["Strategy", "STRATEGY_CLASSES", "build_strategies"]
