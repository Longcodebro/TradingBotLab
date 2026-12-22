import math
from collections.abc import Sequence
from datetime import UTC, datetime

from core.indicators import compute_atr, compute_ema
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext


class SessionRangeBreakoutStrategy(BaseStrategy):
    """Bot 4: Phá vỡ biên độ phiên Á (00-06 UTC) trong phiên London/NY, tối đa 1 lệnh/ngày."""

    id = "session_breakout"
    name = "Session Range Breakout"
    description = "Đánh phá vỡ đỉnh/đáy phiên Á khi biên độ nén vừa phải, thuận xu hướng EMA."
    params_schema = [
        ParamSpec("ema_bias", "int", 100, min=50, max=300, step=10, label="EMA Bias"),
        ParamSpec("max_asia_atr", "float", 3.5, min=1.5, max=6.0, step=0.25, label="Max Asia/ATR"),
        ParamSpec("atr_sl_mult", "float", 2.0, min=1.0, max=4.0, step=0.2, label="ATR SL Mult"),
        ParamSpec("rr_ratio", "float", 2.5, min=1.0, max=5.0, step=0.25, label="R:R Target"),
    ]

    def prepare(self, bars: Sequence[Bar]) -> None:
        self._ema = compute_ema(bars, int(self.params["ema_bias"]))
        self._atr = compute_atr(bars, 14)
        self._asia_high: dict[tuple[int, int, int], float] = {}
        self._asia_low: dict[tuple[int, int, int], float] = {}
        self._traded_days: set[tuple[int, int, int]] = set()

    def on_bar(self, ctx: StrategyContext) -> None:
        bar = ctx.bar
        dt = datetime.fromtimestamp(bar.time, tz=UTC)
        day_key = (dt.year, dt.month, dt.day)
        hour = dt.hour

        # Thu thập đỉnh/đáy phiên Á (00-06 UTC) một cách hoàn toàn causal
        if 0 <= hour <= 6:
            if day_key not in self._asia_high:
                self._asia_high[day_key] = bar.high
                self._asia_low[day_key] = bar.low
            else:
                self._asia_high[day_key] = max(self._asia_high[day_key], bar.high)
                self._asia_low[day_key] = min(self._asia_low[day_key], bar.low)
            return

        if ctx.has_open_position or day_key in self._traded_days:
            return
        if hour < 7 or hour > 15 or day_key not in self._asia_high:
            return

        i = ctx.idx
        ema = self._ema[i]
        atr = self._atr[i]
        if math.isnan(ema) or math.isnan(atr) or atr <= 0:
            return

        ah = self._asia_high[day_key]
        al = self._asia_low[day_key]
        asia_range = ah - al
        max_asia = float(self.params["max_asia_atr"]) * atr
        # Chỉ đánh khi biên độ phiên Á đủ nén (tránh ngày đã chạy hết biên độ từ sớm)
        if asia_range <= 0.3 * atr or asia_range > max_asia:
            return

        sl_dist = max(atr * float(self.params["atr_sl_mult"]), asia_range * 0.75)
        rr = float(self.params["rr_ratio"])

        if bar.close > ah and bar.close > ema:
            self._traded_days.add(day_key)
            ctx.log(f"SessionBO LONG close={bar.close:.5f} > ah={ah:.5f}")
            ctx.buy(sl=bar.close - sl_dist, tp=bar.close + sl_dist * rr, tag="sess_bo_long")
        elif bar.close < al and bar.close < ema:
            self._traded_days.add(day_key)
            ctx.log(f"SessionBO SHORT close={bar.close:.5f} < al={al:.5f}")
            ctx.sell(sl=bar.close + sl_dist, tp=bar.close - sl_dist * rr, tag="sess_bo_short")
