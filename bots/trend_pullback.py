import math
from collections.abc import Sequence
from datetime import UTC, datetime

from core.indicators import compute_atr, compute_ema
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext


class TrendPullbackStrategy(BaseStrategy):
    """Bot 1: Đánh hồi về EMA ngắn thuận xu hướng EMA dài trong phiên thanh khoản cao."""

    id = "trend_pullback"
    name = "Trend Pullback"
    description = "Vào lệnh khi giá hồi về vùng EMA ngắn thuận xu hướng EMA dài (phiên London+NY)."
    params_schema = [
        ParamSpec("ema_trend", "int", 50, min=20, max=250, step=5, label="EMA Trend"),
        ParamSpec("ema_pullback", "int", 20, min=5, max=100, step=1, label="EMA Pullback"),
        ParamSpec("atr_sl_mult", "float", 1.8, min=0.5, max=4.0, step=0.1, label="ATR SL Mult"),
        ParamSpec("rr_ratio", "float", 2.0, min=1.0, max=5.0, step=0.25, label="R:R Target"),
    ]

    def prepare(self, bars: Sequence[Bar]) -> None:
        self._ema_trend = compute_ema(bars, int(self.params["ema_trend"]))
        self._ema_pullback = compute_ema(bars, int(self.params["ema_pullback"]))
        self._atr = compute_atr(bars, 14)

    def on_bar(self, ctx: StrategyContext) -> None:
        i = ctx.idx
        if i < 5 or ctx.has_open_position:
            return

        bar = ctx.bar
        # Tránh phiên Á thanh khoản mỏng (00-06 UTC) và rollover cuối ngày (18-23 UTC)
        hour_utc = datetime.fromtimestamp(bar.time, tz=UTC).hour
        if hour_utc < 7 or hour_utc > 17:
            return

        et = self._ema_trend[i]
        et_prev = self._ema_trend[i - 5]
        ep = self._ema_pullback[i]
        atr = self._atr[i]
        if any(math.isnan(x) for x in (et, et_prev, ep, atr)):
            return

        sl_dist = max(atr, bar.close * 0.001) * float(self.params["atr_sl_mult"])
        rr = float(self.params["rr_ratio"])

        uptrend = bar.close > et and et > et_prev
        downtrend = bar.close < et and et < et_prev

        if uptrend and bar.low <= ep and bar.close > ep and bar.close > bar.open:
            ctx.log(f"TrendPullback LONG close={bar.close:.5f}")
            ctx.buy(sl=bar.close - sl_dist, tp=bar.close + sl_dist * rr, tag="trend_pb_long")
        elif downtrend and bar.high >= ep and bar.close < ep and bar.close < bar.open:
            ctx.log(f"TrendPullback SHORT close={bar.close:.5f}")
            ctx.sell(sl=bar.close + sl_dist, tp=bar.close - sl_dist * rr, tag="trend_pb_short")
