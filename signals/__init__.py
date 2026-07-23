"""Signals layer.

Converts indicator values into standardized BUY / SELL / HOLD trading
signals. This layer contains no strategy logic, no exchange access, no
AI, and no persistence — it is a pure, stateless translation layer between
Indicators and Strategies.
"""

from signals.enums import SignalDirection
from signals.models import Signal

from signals.trend import ema_crossover_signal, sma_crossover_signal
from signals.momentum import cci_signal, macd_signal, rsi_signal, stochastic_signal
from signals.volatility import bollinger_breakout_signal, keltner_breakout_signal
from signals.volume import cmf_signal, obv_trend_signal, vwap_signal
from signals.cloud import ichimoku_signal
from signals.support_resistance import (
    donchian_breakout_signal,
    fibonacci_reaction_signal,
    pivot_reversal_signal,
)

__all__ = [
    "SignalDirection",
    "Signal",
    "ema_crossover_signal",
    "sma_crossover_signal",
    "rsi_signal",
    "macd_signal",
    "stochastic_signal",
    "cci_signal",
    "bollinger_breakout_signal",
    "keltner_breakout_signal",
    "vwap_signal",
    "obv_trend_signal",
    "cmf_signal",
    "ichimoku_signal",
    "donchian_breakout_signal",
    "pivot_reversal_signal",
    "fibonacci_reaction_signal",
]