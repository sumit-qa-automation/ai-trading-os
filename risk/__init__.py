"""Risk Management layer.

The single most critical module in the system. Deterministic and final:
per the system's design principles, the AI Decision Layer only advises,
and the Risk Management Engine has final authority over every trade.

Contains no AI, no exchange access, and no persistence. Every function and
class here is pure/deterministic — same inputs always produce the same
output.
"""

from risk.enums import OrderSide, RejectionReason, RiskDecisionType
from risk.models import AccountState, ApprovedTrade, RejectedTrade, RiskConfig, TradeRequest
from risk.base import RiskCheck

from risk.kill_switch import KillSwitch, KillSwitchCheck
from risk.daily_loss import DailyLossCheck
from risk.drawdown import DrawdownCheck
from risk.exposure import ExposureCheck, MaxOpenTradesCheck

from risk.position_sizing import (
    calculate_notional_value,
    calculate_position_size,
    calculate_risk_amount,
)
from risk.stop_loss import (
    calculate_atr_stop_loss,
    calculate_fixed_stop_loss,
    calculate_stop_distance_pct,
)
from risk.take_profit import (
    calculate_fixed_take_profit,
    calculate_risk_reward_ratio,
    calculate_take_profit_from_rr,
)
from risk.trailing_stop import calculate_trailing_stop, has_trailing_stop_moved

from risk.risk_engine import RiskEngine

__all__ = [
    "OrderSide",
    "RejectionReason",
    "RiskDecisionType",
    "AccountState",
    "ApprovedTrade",
    "RejectedTrade",
    "RiskConfig",
    "TradeRequest",
    "RiskCheck",
    "KillSwitch",
    "KillSwitchCheck",
    "DailyLossCheck",
    "DrawdownCheck",
    "ExposureCheck",
    "MaxOpenTradesCheck",
    "calculate_notional_value",
    "calculate_position_size",
    "calculate_risk_amount",
    "calculate_atr_stop_loss",
    "calculate_fixed_stop_loss",
    "calculate_stop_distance_pct",
    "calculate_fixed_take_profit",
    "calculate_risk_reward_ratio",
    "calculate_take_profit_from_rr",
    "calculate_trailing_stop",
    "has_trailing_stop_moved",
    "RiskEngine",
]