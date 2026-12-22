import math
from collections.abc import Sequence

from core.indicators import compute_atr, compute_rsi, compute_sma
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext
from features.mean_reversion import compute_zscore


class RangeMeanReversionStrategy(BaseStrategy):
    """Bot 2: Hồi quy trung bình sau khi nến trước chạm cực trị Z-Score và nến sau xác nhận đảo."""

    id = "range_mean_reversion"
    name = "Range Mean Reversion"
    description = "Chờ nến xác nhận từ chối giá sau cực trị Z-Score/RSI để tránh bắt dao rơi."
    params_schema = [
        ParamSpec("bb_period", "int", 20, min=10, max=100, step=1, label="BB/Z Period"),
        ParamSpec("z_entry", "float", 2.0, min=1.0, max=3.5, step=0.1, label="Z-Score Entry"),
        ParamSpec("atr_sl_mult", "float", 2.0, min=0.5, max=4.0, step=0.1, label="ATR SL Mult"),
        ParamSpec("rr_ratio", "float", 1.5, min=1.0, max=4.0, step=0.25, label="R:R Target"),
    ]

    def prepare(self, bars: Sequence[Bar]) -> None:
        period = int(self.params["bb_period"])
        self._z = compute_zscore(bars, period)
        self._sma = compute_sma(bars, period)
        self._rsi = compute_rsi(bars, 14)
        self._atr = compute_atr(bars, 14)

    def on_bar(self, ctx: StrategyContext) -> None:
        i = ctx.idx
        if i < 1 or ctx.has_open_position:
            return
        z_prev = self._z[i - 1]
        rsi_prev = self._rsi[i - 1]
        sma = self._sma[i]
        atr = self._atr[i]
        if any(math.isnan(x) for x in (z_prev, rsi_prev, sma, atr)):
            return

        bar = ctx.bar
        prev_bar = ctx.bars[i - 1]
        # Tránh nến tin tức thân quá dài (> 2.2 ATR)
        if abs(bar.close - bar.open) > 2.2 * max(atr, 1e-9):
            return

        z_thr = float(self.params["z_entry"])
        sl_dist = max(atr, bar.close * 0.001) * float(self.params["atr_sl_mult"])
        rr = float(self.params["rr_ratio"])

        # Xác nhận đảo chiều 2 nến: nến trước quá bán + nến hiện tại đóng xanh giữ trên đáy trước
        if (
            z_prev <= -z_thr
            and rsi_prev <= 35.0
            and bar.close > bar.open
            and bar.close > prev_bar.low
            and bar.close < sma
        ):
            tp = max(sma, bar.close + sl_dist * rr)
            ctx.log(f"MeanRev Confirmed LONG z_prev={z_prev:.2f} rsi_prev={rsi_prev:.1f}")
            ctx.buy(sl=bar.close - sl_dist, tp=tp, tag="mr_long")
        elif (
            z_prev >= z_thr
            and rsi_prev >= 65.0
            and bar.close < bar.open
            and bar.close < prev_bar.high
            and bar.close > sma
        ):
            tp = min(sma, bar.close - sl_dist * rr)
            ctx.log(f"MeanRev Confirmed SHORT z_prev={z_prev:.2f} rsi_prev={rsi_prev:.1f}")
            ctx.sell(sl=bar.close + sl_dist, tp=tp, tag="mr_short")
