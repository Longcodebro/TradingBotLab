import math
from collections.abc import Sequence

from core.models import Bar


def compute_donchian(bars: Sequence[Bar], period: int = 20) -> tuple[list[float], list[float]]:
    """Kênh Donchian của `period` nến TRƯỚC đó [i - period .. i - 1] (chống tự so sánh)."""
    if period <= 0:
        raise ValueError("period must be > 0")
    n = len(bars)
    upper = [math.nan] * n
    lower = [math.nan] * n
    for i in range(period, n):
        upper[i] = max(bars[j].high for j in range(i - period, i))
        lower[i] = min(bars[j].low for j in range(i - period, i))
    return upper, lower
