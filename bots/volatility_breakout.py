import math
from collections.abc import Sequence
from datetime import UTC, datetime

from core.indicators import compute_atr
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext
from features.structure import compute_donchian
from features.volatility import compute_bb_bandwidth_percentile


class VolatilityBreakoutStrategy(BaseStrategy):
    """Bot 3A: Phá vỡ kênh Donchian sau giai đoạn nén biến động (BB Bandwidth Squeeze)."""

    id = "volatility_breakout"
    name = "Volatility Breakout"
    description = "Mua/bán khi giá đóng phá Donchian sau pha nén biên độ (phiên London+NY)."
    params_schema = [
        ParamSpec("donchian_period", "int", 20, min=10, max=100, step=1, label="Donchian Period"),
        ParamSpec("squeeze_pct", "float", 35.0, min=10.0, max=80.0, step=5.0, label="Squeeze Pct"),
        ParamSpec("atr_sl_mult", "float", 1.8, min=0.5, max=4.0, step=0.1, label="ATR SL Mult"),
        ParamSpec("rr_ratio", "float", 2.5, min=1.0, max=6.0, step=0.25, label="R:R Target"),
    ]

    def prepare(self, bars: Sequence[Bar]) -> None:
        self._upper, self._lower = compute_donchian(bars, int(self.params["donchian_period"]))
        self._bw_pct = compute_bb_bandwidth_percentile(bars, period=20, std_dev=2.0, window=100)
        self._atr = compute_atr(bars, 14)

    def on_bar(self, ctx: StrategyContext) -> None:
        i = ctx.idx
        if i < 6 or ctx.has_open_position:
            return

        bar = ctx.bar
        # Breakout cần dòng tiền mở phiên London/NY để tránh phá vỡ giả phiên Á
        hour_utc = datetime.fromtimestamp(bar.time, tz=UTC).hour
        if hour_utc < 7 or hour_utc > 17:
            return

        up = self._upper[i]
        lo = self._lower[i]
        atr = self._atr[i]
        if any(math.isnan(x) for x in (up, lo, atr)):
            return

        squeeze_thr = float(self.params["squeeze_pct"])
        had_squeeze = any(
            (not math.isnan(self._bw_pct[k])) and self._bw_pct[k] <= squeeze_thr
            for k in range(max(0, i - 5), i)
        )
        if not had_squeeze:
            return

        sl_dist = max(atr, bar.close * 0.001) * float(self.params["atr_sl_mult"])
        rr = float(self.params["rr_ratio"])

        if bar.close > up:
            ctx.log(f"Breakout LONG close={bar.close:.5f} > {up:.5f}")
            ctx.buy(sl=bar.close - sl_dist, tp=bar.close + sl_dist * rr, tag="vb_long")
        elif bar.close < lo:
            ctx.log(f"Breakout SHORT close={bar.close:.5f} < {lo:.5f}")
            ctx.sell(sl=bar.close + sl_dist, tp=bar.close - sl_dist * rr, tag="vb_short")
