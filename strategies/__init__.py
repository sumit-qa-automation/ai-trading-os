"""Strategies layer.

Combines standardized Signal objects (from the Signals layer) into a single
StrategyDecision per strategy. This layer contains no AI, no exchange
access, no risk management, and no persistence — it is a pure, stateless
translation layer between Signals and the AI Decision Layer.

Every strategy is advisory only. The AI Decision Layer consumes
StrategyDecisions to form its own advice; the Risk Management Engine
retains final, deterministic authority over what actually gets executed.
"""

from strategies.enums import StrategyAction
from strategies.models import StrategyDecision
from strategies.base import Strategy

from strategies.trend_following import TrendFollowingStrategy
from strategies.momentum_strategy import MomentumStrategy
from strategies.breakout_strategy import BreakoutStrategy
from strategies.mean_reversion import MeanReversionStrategy
from strategies.multi_factor import MultiFactorStrategy

__all__ = [
    "StrategyAction",
    "StrategyDecision",
    "Strategy",
    "TrendFollowingStrategy",
    "MomentumStrategy",
    "BreakoutStrategy",
    "MeanReversionStrategy",
    "MultiFactorStrategy",
]