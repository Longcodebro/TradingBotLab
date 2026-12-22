import math

import pytest

from core.models import Bar
from datasets.splitter import split_chronological
from features.mean_reversion import compute_rolling_hurst, compute_zscore
from features.mtf import compute_htf_context
from features.structure import compute_donchian
from features.trend_strength import compute_adx, compute_efficiency_ratio, compute_ema_slope
from features.volatility import compute_atr_percentile, compute_bb_bandwidth_percentile


def _synthetic_bars(n: int = 200) -> list[Bar]:
    bars: list[Bar] = []
    price = 100.0
    for i in range(n):
        wave = math.sin(i / 6.0) * 3.0 + i * 0.05
        o = price
        c = 100.0 + wave
        high = max(o, c) + 1.2
        low = min(o, c) - 1.2
        bars.append(
            Bar(time=1700000000 + i * 900, open=o, high=high, low=low, close=c, volume=100.0)
        )
        price = c
    return bars


def _perturb_after(bars: list[Bar], cut_idx: int) -> list[Bar]:
    out = list(bars)
    for i in range(cut_idx + 1, len(out)):
        b = out[i]
        out[i] = Bar(
            time=b.time,
            open=b.open * 2.5,
            high=b.high * 3.0,
            low=b.low * 0.3,
            close=b.close * 2.0,
            volume=b.volume * 10.0,
        )
    return out


def _assert_same_prefix(a: list[float], b: list[float], end_idx: int) -> None:
    for i in range(end_idx + 1):
        if math.isnan(a[i]) and math.isnan(b[i]):
            continue
        assert a[i] == pytest.approx(b[i], abs=1e-12), f"Look-ahead leak detected at index {i}!"


def test_chronological_splitter_never_shuffles_or_overlaps() -> None:
    bars = _synthetic_bars(200)
    split = split_chronological(bars, train_ratio=0.7, purge_bars=20)
    assert len(split.train) == 140
    assert len(split.oos) == 40
    assert split.train[-1].time < split.oos[0].time


def test_all_features_pass_causal_perturbation_test() -> None:
    """Bất biến cốt lõi: sửa dữ liệu tương lai (> t) KHÔNG ĐƯỢC làm đổi đặc trưng tại <= t."""
    bars = _synthetic_bars(220)
    cut = 150
    future_mutated = _perturb_after(bars, cut)

    _assert_same_prefix(compute_adx(bars, 14), compute_adx(future_mutated, 14), cut)
    _assert_same_prefix(
        compute_ema_slope(bars, 50, 5),
        compute_ema_slope(future_mutated, 50, 5),
        cut,
    )
    _assert_same_prefix(
        compute_efficiency_ratio(bars, 10),
        compute_efficiency_ratio(future_mutated, 10),
        cut,
    )
    _assert_same_prefix(
        compute_atr_percentile(bars, 14, 100),
        compute_atr_percentile(future_mutated, 14, 100),
        cut,
    )
    _assert_same_prefix(
        compute_bb_bandwidth_percentile(bars, 20, 2.0, 100),
        compute_bb_bandwidth_percentile(future_mutated, 20, 2.0, 100),
        cut,
    )
    _assert_same_prefix(compute_zscore(bars, 20), compute_zscore(future_mutated, 20), cut)
    _assert_same_prefix(
        compute_rolling_hurst(bars, 100),
        compute_rolling_hurst(future_mutated, 100),
        cut,
    )
    u1, l1 = compute_donchian(bars, 20)
    u2, l2 = compute_donchian(future_mutated, 20)
    _assert_same_prefix(u1, u2, cut)
    _assert_same_prefix(l1, l2, cut)

    # Kiểm chứng đa khung (MTF): cắt ngay giữa 1 bucket HTF cũng không được rò tương lai
    b1, a1 = compute_htf_context(bars, tf_seconds=3600, ema_fast=5, ema_slow=12, adx_period=7)
    b2, a2 = compute_htf_context(
        future_mutated, tf_seconds=3600, ema_fast=5, ema_slow=12, adx_period=7
    )
    assert b1[: cut + 1] == b2[: cut + 1]
    _assert_same_prefix(a1, a2, cut)
