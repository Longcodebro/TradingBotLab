import math
from collections.abc import Sequence

from core.models import Bar


def compute_zscore(bars: Sequence[Bar], period: int = 20) -> list[float]:
    """Z-Score của giá đóng cửa so với cửa sổ `period` nến gần nhất (causal)."""
    if period <= 1:
        raise ValueError("period must be > 1")
    n = len(bars)
    out = [math.nan] * n
    for i in range(period - 1, n):
        window = [bars[j].close for j in range(i - period + 1, i + 1)]
        mean = sum(window) / period
        var = sum((x - mean) ** 2 for x in window) / period
        std = math.sqrt(var)
        out[i] = 0.0 if std <= 1e-12 else (bars[i].close - mean) / std
    return out


def compute_rolling_hurst(bars: Sequence[Bar], window: int = 100) -> list[float]:
    """
    Ước lượng Hurst exponent causal bằng tỷ lệ phương sai (Variance Ratio đơn giản hóa):
    H < 0.45: thiên về Mean-Reversion (Range).
    H ~ 0.50: Random Walk.
    H > 0.55: thiên về Trending.
    """
    if window < 20:
        raise ValueError("window must be >= 20")
    n = len(bars)
    out = [math.nan] * n
    log_rets = [math.nan] * n
    for i in range(1, n):
        if bars[i - 1].close > 0 and bars[i].close > 0:
            log_rets[i] = math.log(bars[i].close / bars[i - 1].close)

    for i in range(window, n):
        r1 = [log_rets[j] for j in range(i - window + 1, i + 1) if not math.isnan(log_rets[j])]
        if len(r1) < 16:
            continue
        mean1 = sum(r1) / len(r1)
        var1 = sum((x - mean1) ** 2 for x in r1) / len(r1)
        if var1 <= 1e-16:
            out[i] = 0.5
            continue

        # Tổng hợp returns ở lag=4 để ước lượng hệ số Hurst từ log(std_lag/std_1) / log(lag)
        lag = 4
        r_lag = [sum(r1[k : k + lag]) for k in range(0, len(r1) - lag + 1)]
        mean_l = sum(r_lag) / len(r_lag)
        var_l = sum((x - mean_l) ** 2 for x in r_lag) / len(r_lag)
        if var_l <= 1e-16:
            out[i] = 0.5
            continue

        h = 0.5 * (math.log(var_l / var1) / math.log(lag))
        out[i] = max(0.0, min(1.0, h))
    return out
