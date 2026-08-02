"""Manual end-to-end smoke test for the Phase 11 backtesting engine.

Run directly:

    python backtesting_demo.py

This uses no network or exchange credentials. The demo deliberately creates
one take-profit exit, one stop-loss exit, and one risk rejection, proving that
strategy requests traverse the real RiskEngine, Executor, SLTPManager, and
Portfolio while only the exchange adapter is simulated.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from backtesting import BacktestConfig, BacktestEngine, Candle
from risk import OrderSide, RiskConfig, TradeRequest

SEPARATOR = "=" * 62


def make_candles() -> list[Candle]:
    """Create a small deterministic BTC/USDT OHLCV data set."""
    start = datetime(2025, 1, 1, 9, 15, tzinfo=timezone.utc)
    prices = [
        (100.0, 101.0, 99.0, 100.0),  # signal: enter long
        (100.0, 105.0, 99.0, 104.0),  # target at 104 is reached
        (105.0, 106.0, 104.0, 105.0),  # signal: enter second long
        (105.0, 106.0, 102.0, 103.0),  # stop at 103 is reached
        (103.0, 104.0, 102.0, 103.0),  # deliberately invalid request
    ]
    return [
        Candle(
            timestamp=start + timedelta(minutes=index),
            symbol="BTC/USDT",
            open=open_,
            high=high,
            low=low,
            close=close,
            volume=1_000.0 + index * 100.0,
        )
        for index, (open_, high, low, close) in enumerate(prices)
    ]


def example_strategy(candle: Candle) -> Optional[TradeRequest]:
    """Return sample strategy intents for selected completed candles."""
    minute = candle.timestamp.minute
    if minute == 15:
        return TradeRequest("BTC/USDT", OrderSide.BUY, candle.close, "DEMO_MOMENTUM", 98.0, 104.0)
    if minute == 17:
        return TradeRequest("BTC/USDT", OrderSide.BUY, candle.close, "DEMO_MOMENTUM", 103.0, 109.0)
    if minute == 19:
        # A BUY stop above entry must be rejected by the real RiskEngine.
        return TradeRequest("BTC/USDT", OrderSide.BUY, candle.close, "DEMO_INVALID_STOP", 104.0, 108.0)
    return None


def main() -> None:
    """Run the sample data through the full production trading pipeline."""
    print(SEPARATOR)
    print("PHASE 11 BACKTESTING ENGINE DEMO")
    print(SEPARATOR)
    print("Pipeline: strategy request -> RiskEngine -> Executor -> SimulatedExchange -> Portfolio")

    engine = BacktestEngine(
        risk_config=RiskConfig(max_risk_per_trade_pct=0.01, max_exposure_pct=1.0),
        config=BacktestConfig(starting_equity=10_000.0, slippage_bps=0.0),
    )
    result = engine.run(make_candles(), example_strategy)

    print("\nCLOSED TRADES")
    print("-" * 62)
    for trade in result.trade_records:
        print(
            f"{trade.position_id}: {trade.exit_reason:14} "
            f"entry={trade.entry_price:8.2f} exit={trade.exit_price:8.2f} "
            f"qty={trade.quantity:7.2f} pnl={trade.realized_pnl:8.2f}"
        )

    print("\nRISK DECISIONS")
    print("-" * 62)
    print(f"Rejected requests: {result.rejected_trades}")
    for reason, count in result.rejections_by_reason.items():
        print(f"  {reason.value}: {count}")

    print("\nEQUITY CURVE")
    print("-" * 62)
    for timestamp, equity in result.equity_curve:
        print(f"{timestamp.isoformat()}  equity={equity:.2f}")

    print("\nSUMMARY")
    print("-" * 62)
    print(f"Starting equity: {result.starting_equity:.2f}")
    print(f"Ending equity:   {result.ending_equity:.2f}")
    print(f"Total return:    {result.total_return_pct:.2f}%")
    print(f"Closed trades:   {len(result.trade_records)}")
    print("\nBacktest completed without live exchange access.")


if __name__ == "__main__":
    main()
