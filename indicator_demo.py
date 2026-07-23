"""
Smoke test for all indicators.

Run:
    python indicator_demo.py
"""

import pandas as pd

# Trend
from indicators.trend import sma, ema

# Momentum
from indicators.momentum import rsi, macd

# Volatility
from indicators.volatility import atr, bollinger_bands

# Volume
from indicators.volume import vwap, obv, cmf

# Support / Resistance
from indicators.support_resistance import (
    pivot_points,
    donchian_channel,
    fibonacci_levels,
)

# Cloud
from indicators.cloud import ichimoku_cloud


# ----------------------------------------------------
# Sample OHLCV Data
# ----------------------------------------------------

close = pd.Series([
100,101,102,103,104,105,106,107,108,109,
110,111,112,113,114,115,116,117,118,119,
120,121,122,123,124,125,126,127,128,129,
130,131,132,133,134,135,136,137,138,139,
140,141,142,143,144,145,146,147,148,149,
150,151,152,153,154,155,156,157,158,159
], dtype=float)

high = close + 2
low = close - 2

volume = pd.Series([
1000,1050,1100,980,1200,1250,1300,1280,1320,1400,
1380,1420,1450,1500,1520,1490,1510,1530,1540,1560,
1580,1600,1610,1620,1630,1640,1650,1660,1670,1680,
1690,1700,1710,1720,1730,1740,1750,1760,1770,1780,
1790,1800,1810,1820,1830,1840,1850,1860,1870,1880,
1890,1900,1910,1920,1930,1940,1950,1960,1970,1980
], dtype=float)

print("=" * 80)
print("TREND")
print("=" * 80)

print("\nSMA")
print(sma(close, 20).tail())

print("\nEMA")
print(ema(close, 20).tail())

# print("\nSuperTrend")
# print(supertrend(high, low, close).tail())

# print("\nADX")
# print(adx(high, low, close).tail())


print("\n" + "=" * 80)
print("MOMENTUM")
print("=" * 80)

print("\nRSI")
print(rsi(close).tail())

print("\nMACD")
print(macd(close).tail())

# print("\nStochastic")
# print(stochastic(high, low, close).tail())

# print("\nCCI")
# print(cci(high, low, close).tail())


print("\n" + "=" * 80)
print("VOLATILITY")
print("=" * 80)

print("\nATR")
print(atr(high, low, close).tail())

print("\nBollinger Bands")
print(bollinger_bands(close).tail())

# print("\nKeltner Channels")
# print(keltner_channels(high, low, close).tail())


print("\n" + "=" * 80)
print("VOLUME")
print("=" * 80)

print("\nVWAP")
print(vwap(high, low, close, volume).tail())

print("\nOBV")
print(obv(close, volume).tail())

print("\nCMF")
print(cmf(high, low, close, volume).tail())


print("\n" + "=" * 80)
print("SUPPLY / RESISTANCE")
print("=" * 80)

print("\nPivot Points")
print(pivot_points(high, low, close).tail())

print("\nDonchian Channel")
print(donchian_channel(high, low).tail())

print("\nFibonacci Levels")
print(fibonacci_levels(
    high=float(high.max()),
    low=float(low.min()),
))


print("\n" + "=" * 80)
print("ICHIMOKU CLOUD")
print("=" * 80)

print(ichimoku_cloud(high, low, close).tail())


print("\n")
print("=" * 80)
print("ALL INDICATORS EXECUTED SUCCESSFULLY")
print("=" * 80)