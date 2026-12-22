import math
from collections.abc import Sequence
from datetime import UTC, datetime

from core.indicators import compute_atr, compute_ema
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext
from features.structure import compute_donchian


class DonchianTrendStrategy(BaseStrategy):
    """Bot 5: Trend-Following kinh điển (Donchian Breakout + EMA dài + SL rộng, R:R cao)."""

    id = "donchian_trend"
    name = "Donchian Trend"
    description = "Phá vỡ kênh Donchian thuận xu hướng dài hạn với SL rộng tránh nhiễu."
    params_schema = [
        ParamSpec("entry_period", "int", 40, min=15, max=120, step=5, label="Donchian Period"),
        ParamSpec("ema_filter", "int", 200, min=50, max=400, step=10, label="EMA Filter"),
        ParamSpec("atr_sl_mult", "float", 2.5, min=1.0, max=5.0, step=0.25, label="ATR SL Mult"),
        ParamSpec("rr_ratio", "float", 3.0, min=1.5, max=6.0, step=0.25, label="R:R Target"),
    ]

    def prepare(self, bars: Sequence[Bar]) -> None:
        self._upper, self._lower = compute_donchian(bars, int(self.params["entry_period"]))
        self._ema = compute_ema(bars, int(self.params["ema_filter"]))
        self._atr = compute_atr(bars, 14)

    def on_bar(self, ctx: StrategyContext) -> None:
        i = ctx.idx
        if ctx.has_open_position:
            return

        bar = ctx.bar
        hour = datetime.fromtimestamp(bar.time, tz=UTC).hour
        if hour < 7 or hour > 18:
            return

        up = self._upper[i]
        lo = self._lower[i]
        ema = self._ema[i]
        atr = self._atr[i]
        if any(math.isnan(x) for x in (up, lo, ema, atr)) or atr <= 0:
            return

        sl_dist = max(atr, bar.close * 0.001) * float(self.params["atr_sl_mult"])
        rr = float(self.params["rr_ratio"])

        if bar.close > up and bar.close > ema:
            ctx.log(f"DonchianTrend LONG close={bar.close:.5f} > up={up:.5f}")
            ctx.buy(sl=bar.close - sl_dist, tp=bar.close + sl_dist * rr, tag="donch_long")
        elif bar.close < lo and bar.close < ema:
            ctx.log(f"DonchianTrend SHORT close={bar.close:.5f} < lo={lo:.5f}")
            ctx.sell(sl=bar.close + sl_dist, tp=bar.close - sl_dist * rr, tag="donch_short")
