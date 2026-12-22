import math
from collections.abc import Sequence

from core.indicators import compute_atr, compute_bollinger_bands
from core.models import Bar


def _percentile_rank(values: Sequence[float], current: float) -> float:
    valid = [v for v in values if not math.isnan(v)]
    if not valid:
        return math.nan
    below_or_eq = sum(1 for v in valid if v <= current)
    return below_or_eq / len(valid) * 100.0


def compute_atr_percentile(
    bars: Sequence[Bar],
    atr_period: int = 14,
    window: int = 100,
) -> list[float]:
    """Xếp hạng phần trăm (0–100) của ATR hiện tại so với `window` nến trước đó."""
    atr = compute_atr(bars, atr_period)
    n = len(bars)
    out = [math.nan] * n
    for i in range(n):
        if math.isnan(atr[i]):
            continue
        start = max(0, i - window + 1)
        out[i] = _percentile_rank(atr[start : i + 1], atr[i])
    return out


def compute_bb_bandwidth(
    bars: Sequence[Bar],
    period: int = 20,
    std_dev: float = 2.0,
) -> list[float]:
    """Độ rộng dải Bollinger chuẩn hóa theo đường giữa (%)."""
    upper, mid, lower = compute_bollinger_bands(bars, period, std_dev)
    n = len(bars)
    out = [math.nan] * n
    for i in range(n):
        if math.isnan(mid[i]) or abs(mid[i]) <= 1e-12:
            continue
        out[i] = (upper[i] - lower[i]) / abs(mid[i]) * 100.0
    return out


def compute_bb_bandwidth_percentile(
    bars: Sequence[Bar],
    period: int = 20,
    std_dev: float = 2.0,
    window: int = 100,
) -> list[float]:
    bw = compute_bb_bandwidth(bars, period, std_dev)
    n = len(bars)
    out = [math.nan] * n
    for i in range(n):
        if math.isnan(bw[i]):
            continue
        start = max(0, i - window + 1)
        out[i] = _percentile_rank(bw[start : i + 1], bw[i])
    return out
