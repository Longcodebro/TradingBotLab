import math
from collections.abc import Sequence

from core.indicators import compute_ema
from core.models import Bar
from features.trend_strength import compute_adx


def resample_bars_causal(
    bars: Sequence[Bar],
    tf_seconds: int = 14400,
) -> tuple[list[Bar], list[int]]:
    """Tổng hợp nến khung lớn (vd H4=14400s) tuyệt đối causal:
    tại mỗi nến khung nhỏ i, chỉ trỏ tới nến khung lớn ĐÃ ĐÓNG hoàn toàn trước bucket của i.
    """
    if tf_seconds <= 0:
        raise ValueError("tf_seconds must be > 0")
    if not bars:
        return [], []

    htf_bars: list[Bar] = []
    last_closed_idx: list[int] = []

    cur_bucket = bars[0].time // tf_seconds
    cur_open = bars[0].open
    cur_high = bars[0].high
    cur_low = bars[0].low
    cur_close = bars[0].close
    cur_vol = bars[0].volume
    cur_time = cur_bucket * tf_seconds

    last_closed_idx.append(-1)

    for bar in bars[1:]:
        bucket = bar.time // tf_seconds
        if bucket > cur_bucket:
            # Bucket trước đã khép kín hoàn toàn -> đóng gói thành 1 nến HTF
            htf_bars.append(
                Bar(
                    time=cur_time,
                    open=cur_open,
                    high=cur_high,
                    low=cur_low,
                    close=cur_close,
                    volume=cur_vol,
                )
            )
            cur_bucket = bucket
            cur_time = bucket * tf_seconds
            cur_open = bar.open
            cur_high = bar.high
            cur_low = bar.low
            cur_close = bar.close
            cur_vol = bar.volume
        else:
            cur_high = max(cur_high, bar.high)
            cur_low = min(cur_low, bar.low)
            cur_close = bar.close
            cur_vol += bar.volume

        # Luôn chỉ đọc cây HTF đã đóng mới nhất (len(htf_bars) - 1), không đọc cây đang chạy
        last_closed_idx.append(len(htf_bars) - 1)

    return htf_bars, last_closed_idx


def compute_htf_context(
    bars: Sequence[Bar],
    tf_seconds: int = 14400,
    ema_fast: int = 20,
    ema_slow: int = 50,
    adx_period: int = 14,
) -> tuple[list[int], list[float]]:
    """Tính xu hướng khung lớn (HTF bias: +1/-1/0) và HTF ADX, chiếu ngược về khung nhỏ causal."""
    htf_bars, last_closed = resample_bars_causal(bars, tf_seconds=tf_seconds)
    n = len(bars)
    if not htf_bars:
        return [0] * n, [math.nan] * n

    ef = compute_ema(htf_bars, ema_fast)
    es = compute_ema(htf_bars, ema_slow)
    adx = compute_adx(htf_bars, adx_period)

    bias_out: list[int] = [0] * n
    adx_out: list[float] = [math.nan] * n

    for i, h_idx in enumerate(last_closed):
        if h_idx < 0:
            continue
        f_val = ef[h_idx]
        s_val = es[h_idx]
        a_val = adx[h_idx]
        adx_out[i] = a_val
        if math.isnan(f_val) or math.isnan(s_val):
            continue
        close_val = htf_bars[h_idx].close
        if f_val > s_val and close_val > s_val:
            bias_out[i] = 1
        elif f_val < s_val and close_val < s_val:
            bias_out[i] = -1

    return bias_out, adx_out
