import math
from collections.abc import Sequence

from core.indicators import compute_atr, compute_rsi, compute_sma
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext
from features.mean_reversion import compute_zscore


class RangeMeanReversionStrategy(BaseStrategy):
    """Bot 2: Hồi quy trung bình trong biên khi Z-Score + RSI chạm cực trị (SL cứng)."""

    id = "range_mean_reversion"
    name = "Range Mean Reversion"
    description = "Đánh hồi về trung bình khi Z-Score và RSI quá bán/quá mua, có lọc tin mạnh."
    params_schema = [
        ParamSpec("bb_period", "int", 20, min=10, max=100, step=1, label="BB/Z Period"),
        ParamSpec("z_entry", "float", 2.0, min=1.0, max=3.5, step=0.1, label="Z-Score Entry"),
        ParamSpec("atr_sl_mult", "float", 1.5, min=0.5, max=4.0, step=0.1, label="ATR SL Mult"),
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
        if ctx.has_open_position:
            return
        z = self._z[i]
        sma = self._sma[i]
        rsi = self._rsi[i]
        atr = self._atr[i]
        if any(math.isnan(x) for x in (z, sma, rsi, atr)):
            return

        bar = ctx.bar
        # Lọc tránh bắt dao rơi khi xuất hiện nến tin tức thân quá dài (> 2.5 ATR)
        if abs(bar.close - bar.open) > 2.5 * max(atr, 1e-9):
            return

        z_thr = float(self.params["z_entry"])
        sl_dist = max(atr, bar.close * 0.001) * float(self.params["atr_sl_mult"])
        rr = float(self.params["rr_ratio"])

        if z <= -z_thr and rsi <= 32.0:
            tp = max(sma, bar.close + sl_dist) if sma > bar.close else bar.close + sl_dist * rr
            ctx.log(f"MeanRev LONG z={z:.2f} rsi={rsi:.1f}")
            ctx.buy(sl=bar.close - sl_dist, tp=tp, tag="mr_long")
        elif z >= z_thr and rsi >= 68.0:
            tp = min(sma, bar.close - sl_dist) if sma < bar.close else bar.close - sl_dist * rr
            ctx.log(f"MeanRev SHORT z={z:.2f} rsi={rsi:.1f}")
            ctx.sell(sl=bar.close + sl_dist, tp=tp, tag="mr_short")
