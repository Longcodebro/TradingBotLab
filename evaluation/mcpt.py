"""NeuroTrader Monte Carlo Permutation Test (MCPT) kiểm chứng p-value chống overfitting."""

import math
import random

from core.backtester import run_backtest
from core.models import Bar


def permute_ohlc_bars(
    bars: list[Bar],
    start_index: int = 200,
    seed: int | None = None,
) -> list[Bar]:
    """Hoán vị log-returns của nến OHLC để phá cấu trúc xu hướng nhưng giữ phân phối biến động."""
    if len(bars) <= start_index + 2:
        return list(bars)
    rng = random.Random(seed)
    inter_gaps: list[float] = []
    intra_shapes: list[tuple[float, float, float]] = []

    for i in range(start_index, len(bars)):
        pc = max(bars[i - 1].close, 1e-9)
        cur = bars[i]
        o = max(cur.open, 1e-9)
        h = max(cur.high, o)
        l_val = max(min(cur.low, o), 1e-9)
        c = max(cur.close, 1e-9)
        inter_gaps.append(math.log(o / pc))
        intra_shapes.append((math.log(h / o), math.log(l_val / o), math.log(c / o)))

    rng.shuffle(inter_gaps)
    rng.shuffle(intra_shapes)

    out: list[Bar] = list(bars[:start_index])
    prev_close = bars[start_index - 1].close
    for idx, i in enumerate(range(start_index, len(bars))):
        gap = inter_gaps[idx]
        r_h, r_l, r_c = intra_shapes[idx]
        o = prev_close * math.exp(gap)
        h_raw = o * math.exp(r_h)
        l_raw = o * math.exp(r_l)
        c = o * math.exp(r_c)
        out.append(
            Bar(
                time=bars[i].time,
                open=o,
                high=max(h_raw, o, c),
                low=min(l_raw, o, c),
                close=c,
                volume=bars[i].volume,
            )
        )
        prev_close = c
    return out


def compute_mcpt_pvalue(
    bars: list[Bar],
    strategy_factory,
    symbol: str,
    real_pf: float,
    n_perms: int = 20,
) -> float:
    """Tính p-value: xác suất chiến lược đạt PF >= real_pf trên dữ liệu ngẫu nhiên."""
    if len(bars) < 260 or real_pf <= 0:
        return 1.0
    beats = 0
    for p_idx in range(n_perms):
        perm = permute_ohlc_bars(bars, start_index=205, seed=1000 + p_idx)
        res = run_backtest(perm, strategy_factory(), symbol=symbol)
        if res.profit_factor >= real_pf:
            beats += 1
    return round((beats + 1) / (n_perms + 1), 4)
