"""Chỉ báo kỹ thuật thuần Python (100% causal, không dùng dữ liệu tương lai)."""

import math

from core.models import Bar


def compute_ema(values: list[float], period: int) -> list[float]:
    n = len(values)
    out = [math.nan] * n
    if n < period or period <= 0:
        return out
    alpha = 2.0 / (period + 1)
    sma = sum(values[:period]) / period
    out[period - 1] = sma
    prev = sma
    for i in range(period, n):
        prev = alpha * values[i] + (1.0 - alpha) * prev
        out[i] = prev
    return out


def compute_atr(bars: list[Bar], period: int = 14) -> list[float]:
    n = len(bars)
    out = [math.nan] * n
    if n <= period:
        return out
    trs = [0.0] * n
    trs[0] = bars[0].high - bars[0].low
    for i in range(1, n):
        pc = bars[i - 1].close
        trs[i] = max(bars[i].high - bars[i].low, abs(bars[i].high - pc), abs(bars[i].low - pc))
    first_atr = sum(trs[1 : period + 1]) / period
    out[period] = first_atr
    prev = first_atr
    for i in range(period + 1, n):
        prev = (prev * (period - 1) + trs[i]) / period
        out[i] = prev
    return out


def compute_donchian(bars: list[Bar], period: int) -> tuple[list[float], list[float]]:
    n = len(bars)
    hi = [math.nan] * n
    lo = [math.nan] * n
    if n < period or period <= 0:
        return hi, lo
    for i in range(period - 1, n):
        window = bars[i - period + 1 : i + 1]
        hi[i] = max(b.high for b in window)
        lo[i] = min(b.low for b in window)
    return hi, lo


def compute_rsi(closes: list[float], period: int = 14) -> list[float]:
    n = len(closes)
    out = [math.nan] * n
    if n <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gains += diff
        else:
            losses -= diff
    avg_g = gains / period
    avg_l = losses / period
    out[period] = 100.0 if avg_l == 0 else 100.0 - (100.0 / (1.0 + avg_g / avg_l))
    for i in range(period + 1, n):
        diff = closes[i] - closes[i - 1]
        g = max(diff, 0.0)
        l_val = max(-diff, 0.0)
        avg_g = (avg_g * (period - 1) + g) / period
        avg_l = (avg_l * (period - 1) + l_val) / period
        out[i] = 100.0 if avg_l == 0 else 100.0 - (100.0 / (1.0 + avg_g / avg_l))
    return out
