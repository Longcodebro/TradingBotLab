import math
from collections.abc import Sequence

from core.models import Bar


def compute_sma(bars: Sequence[Bar], period: int) -> list[float]:
    if period <= 0:
        raise ValueError("period must be > 0")
    n = len(bars)
    out = [math.nan] * n
    if n < period:
        return out
    rolling_sum = sum(bars[i].close for i in range(period))
    out[period - 1] = rolling_sum / period
    for i in range(period, n):
        rolling_sum += bars[i].close - bars[i - period].close
        out[i] = rolling_sum / period
    return out


def compute_ema(bars: Sequence[Bar], period: int) -> list[float]:
    return _ema_from_series([b.close for b in bars], period)


def _ema_from_series(values: Sequence[float], period: int) -> list[float]:
    if period <= 0:
        raise ValueError("period must be > 0")
    n = len(values)
    out = [math.nan] * n
    # Tìm đoạn đầu tiên có đủ `period` giá trị hợp lệ (không phải NaN)
    valid_indices = [idx for idx, v in enumerate(values) if not math.isnan(v)]
    if len(valid_indices) < period:
        return out

    start_idx = valid_indices[period - 1]
    seed_slice = [values[idx] for idx in valid_indices[:period]]
    ema_val = sum(seed_slice) / period
    out[start_idx] = ema_val

    alpha = 2.0 / (period + 1.0)
    for i in range(start_idx + 1, n):
        v = values[i]
        if math.isnan(v):
            continue
        ema_val = (v - ema_val) * alpha + ema_val
        out[i] = ema_val
    return out


def compute_bollinger_bands(
    bars: Sequence[Bar],
    period: int = 20,
    std_dev: float = 2.0,
) -> tuple[list[float], list[float], list[float]]:
    n = len(bars)
    upper = [math.nan] * n
    mid = compute_sma(bars, period)
    lower = [math.nan] * n
    for i in range(period - 1, n):
        mean = mid[i]
        variance = sum((bars[j].close - mean) ** 2 for j in range(i - period + 1, i + 1)) / period
        sd = math.sqrt(variance)
        upper[i] = mean + std_dev * sd
        lower[i] = mean - std_dev * sd
    return upper, mid, lower


def compute_rsi(bars: Sequence[Bar], period: int = 14) -> list[float]:
    if period <= 0:
        raise ValueError("period must be > 0")
    n = len(bars)
    out = [math.nan] * n
    if n <= period:
        return out

    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        diff = bars[i].close - bars[i - 1].close
        if diff >= 0:
            gains += diff
        else:
            losses -= diff

    avg_gain = gains / period
    avg_loss = losses / period
    out[period] = 100.0 if avg_loss == 0 else 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))

    # Wilder smoothing chuẩn TradingView
    for i in range(period + 1, n):
        diff = bars[i].close - bars[i - 1].close
        gain = diff if diff > 0 else 0.0
        loss = -diff if diff < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        out[i] = 100.0 if avg_loss == 0 else 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))
    return out


def compute_macd(
    bars: Sequence[Bar],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[list[float], list[float], list[float]]:
    n = len(bars)
    fast_ema = compute_ema(bars, fast)
    slow_ema = compute_ema(bars, slow)
    macd_line = [
        math.nan
        if (math.isnan(fast_ema[i]) or math.isnan(slow_ema[i]))
        else fast_ema[i] - slow_ema[i]
        for i in range(n)
    ]
    signal_line = _ema_from_series(macd_line, signal)
    hist = [
        math.nan
        if (math.isnan(macd_line[i]) or math.isnan(signal_line[i]))
        else macd_line[i] - signal_line[i]
        for i in range(n)
    ]
    return macd_line, signal_line, hist


def compute_atr(bars: Sequence[Bar], period: int = 14) -> list[float]:
    n = len(bars)
    out = [math.nan] * n
    if n < period:
        return out
    trs = [0.0] * n
    trs[0] = bars[0].high - bars[0].low
    for i in range(1, n):
        prev_c = bars[i - 1].close
        trs[i] = max(
            bars[i].high - bars[i].low,
            abs(bars[i].high - prev_c),
            abs(bars[i].low - prev_c),
        )
    atr_val = sum(trs[:period]) / period
    out[period - 1] = atr_val
    for i in range(period, n):
        atr_val = (atr_val * (period - 1) + trs[i]) / period
        out[i] = atr_val
    return out
