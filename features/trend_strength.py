import math
from collections.abc import Sequence

from core.indicators import compute_ema
from core.models import Bar


def compute_adx(bars: Sequence[Bar], period: int = 14) -> list[float]:
    """Tính ADX (Wilder) hoàn toàn causal để đo độ mạnh xu hướng."""
    if period <= 0:
        raise ValueError("period must be > 0")
    n = len(bars)
    adx = [math.nan] * n
    if n <= period * 2:
        return adx

    tr = [0.0] * n
    plus_dm = [0.0] * n
    minus_dm = [0.0] * n
    for i in range(1, n):
        up_move = bars[i].high - bars[i - 1].high
        down_move = bars[i - 1].low - bars[i].low
        plus_dm[i] = up_move if (up_move > down_move and up_move > 0) else 0.0
        minus_dm[i] = down_move if (down_move > up_move and down_move > 0) else 0.0
        tr[i] = max(
            bars[i].high - bars[i].low,
            abs(bars[i].high - bars[i - 1].close),
            abs(bars[i].low - bars[i - 1].close),
        )

    sm_tr = sum(tr[1 : period + 1])
    sm_plus = sum(plus_dm[1 : period + 1])
    sm_minus = sum(minus_dm[1 : period + 1])

    dx = [math.nan] * n
    for i in range(period, n):
        if i > period:
            sm_tr = sm_tr - (sm_tr / period) + tr[i]
            sm_plus = sm_plus - (sm_plus / period) + plus_dm[i]
            sm_minus = sm_minus - (sm_minus / period) + minus_dm[i]
        if sm_tr <= 1e-12:
            dx[i] = 0.0
            continue
        pdi = 100.0 * (sm_plus / sm_tr)
        mdi = 100.0 * (sm_minus / sm_tr)
        denom = pdi + mdi
        dx[i] = 0.0 if denom <= 1e-12 else 100.0 * abs(pdi - mdi) / denom

    first_valid = [dx[i] for i in range(period, period * 2) if not math.isnan(dx[i])]
    if len(first_valid) < period:
        return adx
    adx_val = sum(first_valid) / period
    adx[period * 2 - 1] = adx_val
    for i in range(period * 2, n):
        if not math.isnan(dx[i]):
            adx_val = (adx_val * (period - 1) + dx[i]) / period
            adx[i] = adx_val
    return adx


def compute_ema_slope(bars: Sequence[Bar], period: int = 50, lookback: int = 5) -> list[float]:
    """Độ dốc tương đối (%) của đường EMA so với `lookback` nến trước đó."""
    ema = compute_ema(bars, period)
    n = len(bars)
    out = [math.nan] * n
    for i in range(lookback, n):
        prev = ema[i - lookback]
        cur = ema[i]
        if math.isnan(prev) or math.isnan(cur) or abs(prev) <= 1e-12:
            continue
        out[i] = (cur - prev) / abs(prev) * 100.0
    return out


def compute_efficiency_ratio(bars: Sequence[Bar], period: int = 10) -> list[float]:
    """Kaufman Efficiency Ratio in [0, 1]: gần 1 = xu hướng thẳng, gần 0 = đi ngang nhiễu."""
    n = len(bars)
    out = [math.nan] * n
    if n <= period:
        return out
    for i in range(period, n):
        change = abs(bars[i].close - bars[i - period].close)
        volatility = sum(
            abs(bars[j].close - bars[j - 1].close) for j in range(i - period + 1, i + 1)
        )
        out[i] = 0.0 if volatility <= 1e-12 else change / volatility
    return out
