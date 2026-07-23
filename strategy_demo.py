"""Manual smoke test for the Strategies layer.

This script is NOT a unit test suite (no pytest, no mocking). Its only job
is to prove, end-to-end, that:

  1. Every public Strategy in the `strategies` package imports cleanly.
  2. The full Signals -> Strategies pipeline runs on realistic OHLCV data
     without raising.
  3. Each strategy returns a valid StrategyDecision built from real Signal
     objects (not synthetic/mocked ones).

Run it directly:

    python strategy_demo.py

It is safe to run repeatedly and touches no network, exchange, or database.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional

import numpy as np
import pandas as pd

from signals import (
    Signal,
    bollinger_breakout_signal,
    cci_signal,
    cmf_signal,
    donchian_breakout_signal,
    ema_crossover_signal,
    fibonacci_reaction_signal,
    ichimoku_signal,
    keltner_breakout_signal,
    macd_signal,
    obv_trend_signal,
    pivot_reversal_signal,
    rsi_signal,
    sma_crossover_signal,
    stochastic_signal,
    vwap_signal,
)
from strategies import (
    BreakoutStrategy,
    MeanReversionStrategy,
    MomentumStrategy,
    MultiFactorStrategy,
    Strategy,
    StrategyDecision,
    TrendFollowingStrategy,
)

SEPARATOR = "=" * 50


# --------------------------------------------------------------------------
# Market data generation (mirrors signal_demo.py so results are comparable)
# --------------------------------------------------------------------------


def generate_market_data(num_candles: int = 120, seed: int = 42) -> pd.DataFrame:
    """Generate a realistic-looking synthetic OHLCV dataset.

    Built from three stitched regimes (uptrend, sideways, downtrend) plus
    per-candle noise, so indicators see varied, non-linear behavior.

    Args:
        num_candles: Total number of candles to generate. Must be >= 60 so
            every downstream indicator (longest lookback: Ichimoku's 52
            period Senkou Span B) has enough history to produce non-NaN
            output.
        seed: Random seed, for reproducible demo runs.

    Returns:
        A DataFrame indexed by a daily DatetimeIndex with columns:
        open, high, low, close, volume.

    Raises:
        ValueError: If num_candles is too small for the indicators used
            in this demo.
    """
    if num_candles < 60:
        raise ValueError("num_candles must be >= 60 to support all indicators")

    rng = np.random.default_rng(seed)

    third = num_candles // 3
    remainder = num_candles - 2 * third

    uptrend = np.linspace(0, 25, third) + rng.normal(0, 1.0, third).cumsum() * 0.15
    sideways_base = uptrend[-1] if third > 0 else 0.0
    sideways = sideways_base + rng.normal(0, 1.5, third)
    downtrend_base = sideways[-1] if third > 0 else sideways_base
    downtrend = downtrend_base - np.linspace(0, 18, remainder) + rng.normal(0, 1.0, remainder).cumsum() * 0.1

    trend = np.concatenate([uptrend, sideways, downtrend])
    close = 100.0 + trend + rng.normal(0, 0.6, num_candles)
    close = np.maximum(close, 1.0)

    daily_range = np.abs(rng.normal(1.2, 0.5, num_candles)) + 0.3
    open_ = close + rng.normal(0, 0.4, num_candles)
    high = np.maximum(open_, close) + daily_range * rng.uniform(0.2, 0.8, num_candles)
    low = np.minimum(open_, close) - daily_range * rng.uniform(0.2, 0.8, num_candles)
    low = np.maximum(low, 0.5)

    base_volume = rng.integers(50_000, 150_000, num_candles).astype(float)
    volume_spikes = rng.choice([1.0, 1.0, 1.0, 2.5, 3.0], size=num_candles)
    volume = (base_volume * volume_spikes).round()

    index = pd.date_range(end=pd.Timestamp.now("UTC").normalize(), periods=num_candles, freq="D")

    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=index,
    )


# --------------------------------------------------------------------------
# Minimal indicator math (standalone here so this demo has no dependency
# on the Indicators module's internal implementation/import path).
# --------------------------------------------------------------------------


def sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(window=period, min_periods=period).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False, min_periods=period).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    result = 100 - (100 / (1 + rs))
    return result.fillna(50.0)


def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal_period: int = 9):
    macd_line = ema(series, fast) - ema(series, slow)
    signal_line = macd_line.ewm(span=signal_period, adjust=False, min_periods=signal_period).mean()
    return macd_line, signal_line


def stochastic(high: pd.Series, low: pd.Series, close: pd.Series, k_period: int = 14, d_period: int = 3):
    lowest_low = low.rolling(window=k_period, min_periods=k_period).min()
    highest_high = high.rolling(window=k_period, min_periods=k_period).max()
    denom = (highest_high - lowest_low).replace(0, np.nan)
    percent_k = 100 * (close - lowest_low) / denom
    percent_k = percent_k.fillna(50.0)
    percent_d = percent_k.rolling(window=d_period, min_periods=d_period).mean()
    return percent_k, percent_d


def cci(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 20) -> pd.Series:
    typical_price = (high + low + close) / 3
    sma_tp = typical_price.rolling(window=period, min_periods=period).mean()
    mean_dev = typical_price.rolling(window=period, min_periods=period).apply(
        lambda x: np.mean(np.abs(x - x.mean())), raw=True
    )
    return (typical_price - sma_tp) / (0.015 * mean_dev.replace(0, np.nan))


def bollinger_bands(series: pd.Series, period: int = 20, num_std: float = 2.0):
    middle = sma(series, period)
    std = series.rolling(window=period, min_periods=period).std()
    return middle + num_std * std, middle - num_std * std


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    prev_close = close.shift(1)
    true_range = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    return true_range.rolling(window=period, min_periods=period).mean()


def keltner_channels(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 20, multiplier: float = 2.0):
    middle = ema(close, period)
    band_width = multiplier * atr(high, low, close, period)
    return middle + band_width, middle - band_width


def vwap(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series) -> pd.Series:
    typical_price = (high + low + close) / 3
    cumulative_pv = (typical_price * volume).cumsum()
    cumulative_vol = volume.cumsum().replace(0, np.nan)
    return cumulative_pv / cumulative_vol


def obv(close: pd.Series, volume: pd.Series) -> pd.Series:
    direction = np.sign(close.diff().fillna(0))
    return (direction * volume).cumsum()


def cmf(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, period: int = 20) -> pd.Series:
    range_ = (high - low).replace(0, np.nan)
    money_flow_multiplier = ((close - low) - (high - close)) / range_
    money_flow_volume = money_flow_multiplier.fillna(0) * volume
    return money_flow_volume.rolling(window=period, min_periods=period).sum() / volume.rolling(
        window=period, min_periods=period
    ).sum()


def ichimoku(high: pd.Series, low: pd.Series, tenkan_period: int = 9, kijun_period: int = 26, senkou_b_period: int = 52):
    tenkan = (high.rolling(tenkan_period, min_periods=tenkan_period).max() + low.rolling(tenkan_period, min_periods=tenkan_period).min()) / 2
    kijun = (high.rolling(kijun_period, min_periods=kijun_period).max() + low.rolling(kijun_period, min_periods=kijun_period).min()) / 2
    senkou_a = (tenkan + kijun) / 2
    senkou_b = (high.rolling(senkou_b_period, min_periods=senkou_b_period).max() + low.rolling(senkou_b_period, min_periods=senkou_b_period).min()) / 2
    return tenkan, kijun, senkou_a, senkou_b


def donchian_channels(high: pd.Series, low: pd.Series, period: int = 20):
    return high.rolling(window=period, min_periods=period).max(), low.rolling(window=period, min_periods=period).min()


def classic_pivot_points(prev_high: float, prev_low: float, prev_close: float):
    pivot = (prev_high + prev_low + prev_close) / 3
    support1 = 2 * pivot - prev_high
    resistance1 = 2 * pivot - prev_low
    return pivot, support1, resistance1


def fibonacci_levels(swing_high: float, swing_low: float) -> dict:
    span = swing_high - swing_low
    return {
        0.236: swing_high - 0.236 * span,
        0.382: swing_high - 0.382 * span,
        0.5: swing_high - 0.5 * span,
        0.618: swing_high - 0.618 * span,
        0.786: swing_high - 0.786 * span,
    }


# --------------------------------------------------------------------------
# Test harness
# --------------------------------------------------------------------------


@dataclass
class DemoResult:
    """Outcome of running a single signal or strategy callable."""

    label: str
    output: Optional[object]
    error: Optional[Exception]

    @property
    def passed(self) -> bool:
        return self.error is None


def run_step(label: str, func: Callable[[], object], results: List[DemoResult]) -> Optional[object]:
    """Execute a single callable, capturing success or failure.

    Args:
        label: Human-readable name for this step (e.g. "RSI", "MOMENTUM").
        func: Zero-argument callable to execute.
        results: Accumulator list that this result is appended to.

    Returns:
        The callable's return value on success, or None on failure.
    """
    try:
        output = func()
        results.append(DemoResult(label, output, None))
        return output
    except Exception as exc:  # noqa: BLE001 - intentionally broad for a smoke test
        print(f"\u274c {label} failed:")
        print(f"   {exc!r}")
        results.append(DemoResult(label, None, exc))
        return None


def generate_all_signals(data: pd.DataFrame, signal_results: List[DemoResult]) -> List[Signal]:
    """Compute indicators and run every Signals-layer function.

    Failures are captured individually via `run_step` so a single broken
    signal doesn't prevent the rest of the pipeline (including Strategies)
    from being exercised.

    Args:
        data: OHLCV DataFrame with open/high/low/close/volume columns.
        signal_results: Accumulator list for per-signal DemoResults.

    Returns:
        The list of Signal objects that were generated successfully.
    """
    open_, high, low, close, volume = (
        data["open"],
        data["high"],
        data["low"],
        data["close"],
        data["volume"],
    )

    ema_fast, ema_slow = ema(close, 12), ema(close, 26)
    sma_fast, sma_slow = sma(close, 10), sma(close, 30)
    tenkan, kijun, senkou_a, senkou_b = ichimoku(high, low)

    rsi_series = rsi(close, 14)
    macd_line, macd_sig = macd(close)
    stoch_k, stoch_d = stochastic(high, low, close)
    cci_series = cci(high, low, close)

    bb_upper, bb_lower = bollinger_bands(close)
    kc_upper, kc_lower = keltner_channels(high, low, close)

    vwap_series = vwap(high, low, close, volume)
    obv_series = obv(close, volume)
    cmf_series = cmf(high, low, close, volume)

    donchian_upper, donchian_lower = donchian_channels(high, low)

    prev_high, prev_low, prev_close = high.iloc[-2], low.iloc[-2], close.iloc[-2]
    pivot, support1, resistance1 = classic_pivot_points(prev_high, prev_low, prev_close)

    recent_window = close.iloc[-40:]
    fib_levels = fibonacci_levels(swing_high=recent_window.max(), swing_low=recent_window.min())

    signal_specs: List[tuple] = [
        ("EMA Cross", lambda: ema_crossover_signal(ema_fast, ema_slow)),
        ("SMA Cross", lambda: sma_crossover_signal(sma_fast, sma_slow)),
        ("Ichimoku Cloud", lambda: ichimoku_signal(close, senkou_a, senkou_b, tenkan, kijun)),
        ("RSI", lambda: rsi_signal(rsi_series)),
        ("MACD", lambda: macd_signal(macd_line, macd_sig)),
        ("Stochastic", lambda: stochastic_signal(stoch_k, stoch_d)),
        ("CCI", lambda: cci_signal(cci_series)),
        ("Bollinger Breakout", lambda: bollinger_breakout_signal(close, bb_upper, bb_lower)),
        ("Keltner Breakout", lambda: keltner_breakout_signal(close, kc_upper, kc_lower)),
        ("VWAP", lambda: vwap_signal(close, vwap_series)),
        ("OBV Trend", lambda: obv_trend_signal(obv_series)),
        ("CMF", lambda: cmf_signal(cmf_series)),
        ("Donchian Breakout", lambda: donchian_breakout_signal(close, donchian_upper, donchian_lower)),
        ("Pivot Reversal", lambda: pivot_reversal_signal(close, pivot, support1, resistance1)),
        (
            "Fibonacci Reaction",
            lambda: fibonacci_reaction_signal(close, fib_levels, tolerance_pct=0.02),
        ),
    ]

    signals: List[Signal] = []
    for label, func in signal_specs:
        output = run_step(label, func, signal_results)
        if output is not None:
            signals.append(output)

    return signals


def print_header(title: str) -> None:
    print(f"\n{SEPARATOR}")
    print(title)
    print(SEPARATOR)


def print_summary(title: str, results: List[DemoResult]) -> None:
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = total - passed

    print(f"\n{SEPARATOR}")
    print(title)
    print(SEPARATOR)
    print(f"Total {'Signals' if 'SIGNAL' in title else 'Strategies'} Tested: {total}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    if failed == 0:
        print("\u2705 ALL EXECUTED SUCCESSFULLY")
    else:
        print("\nFailed:")
        for result in results:
            if not result.passed:
                print(f"  - {result.label}: {result.error!r}")


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def main() -> None:
    """Run the full Signals -> Strategies pipeline against synthetic market data."""
    data = generate_market_data(num_candles=120)

    # --- Stage 1: generate every Signal ------------------------------------
    print_header("GENERATING SIGNALS")
    signal_results: List[DemoResult] = []
    signals = generate_all_signals(data, signal_results)
    print(f"Generated {len(signals)}/{len(signal_results)} signal(s) successfully.")

    # --- Stage 2: run every Strategy ----------------------------------------
    print_header("STRATEGY DECISIONS")
    strategy_results: List[DemoResult] = []

    strategies: List[Strategy] = [
        TrendFollowingStrategy(),
        MomentumStrategy(),
        BreakoutStrategy(),
        MeanReversionStrategy(),
        MultiFactorStrategy(),
    ]

    for strategy in strategies:
        decision: Optional[StrategyDecision] = run_step(
            strategy.name, lambda strategy=strategy: strategy.evaluate(signals), strategy_results
        )
        if decision is not None:
            print(f"\n{strategy.name}")
            print(decision)

    # --- Summaries -----------------------------------------------------
    print_summary("SIGNAL GENERATION SUMMARY", signal_results)
    print_summary("STRATEGY SMOKE TEST SUMMARY", strategy_results)


if __name__ == "__main__":
    main()