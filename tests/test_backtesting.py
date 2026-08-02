from datetime import datetime, timedelta, timezone

from backtesting import BacktestConfig, BacktestEngine, Candle
from risk import OrderSide, RiskConfig, TradeRequest


def _candle(index, open_, high, low, close):
    return Candle(datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=index), "BTC/USDT", open_, high, low, close)


def test_backtest_uses_risk_executor_and_stop_loss_conservatively():
    candles = [_candle(0, 100, 101, 99, 100), _candle(1, 100, 103, 97, 100)]
    engine = BacktestEngine(RiskConfig(max_exposure_pct=1.0), BacktestConfig(starting_equity=10_000))

    result = engine.run(candles, lambda candle: TradeRequest("BTC/USDT", OrderSide.BUY, candle.close, "test", 98, 104) if candle == candles[0] else None)

    assert len(result.trade_records) == 1
    assert result.trade_records[0].exit_reason == "STOP_LOSS"
    assert result.trade_records[0].exit_price == 98
    assert result.ending_equity < 10_000


def test_backtest_records_risk_rejections_without_execution():
    candles = [_candle(0, 100, 101, 99, 100)]
    engine = BacktestEngine(RiskConfig(max_exposure_pct=0.01))

    result = engine.run(candles, lambda candle: TradeRequest("BTC/USDT", OrderSide.BUY, 100, "test", 98, 104))

    assert result.rejected_trades == 1
    assert not result.trade_records
