import math
from collections.abc import Sequence
from datetime import UTC, datetime

from core.indicators import compute_atr
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext


class LondonSweepReversalStrategy(BaseStrategy):
    """Bot 6 (ICT Judas Swing): Quét đỉnh/đáy phiên Á trong phiên London/NY rồi đóng rút chân."""

    id = "london_sweep"
    name = "London Asia-Sweep (ICT)"
    description = "Quét thanh khoản đỉnh/đáy phiên Á rồi rút chân quay lại biên (1 lệnh/ngày)."
    params_schema = [
        ParamSpec("min_wick_ratio", "float", 0.35, min=0.2, max=0.8, step=0.05, label="Min Wick"),
        ParamSpec("max_asia_atr", "float", 4.0, min=1.5, max=6.0, step=0.25, label="Max Asia/ATR"),
        ParamSpec("atr_sl_mult", "float", 1.8, min=0.8, max=4.0, step=0.2, label="ATR SL Mult"),
        ParamSpec("rr_ratio", "float", 2.0, min=1.0, max=5.0, step=0.25, label="R:R Target"),
    ]

    def prepare(self, bars: Sequence[Bar]) -> None:
        self._atr = compute_atr(bars, 14)
        self._asia_high: dict[tuple[int, int, int], float] = {}
        self._asia_low: dict[tuple[int, int, int], float] = {}
        self._traded_days: set[tuple[int, int, int]] = set()

    def on_bar(self, ctx: StrategyContext) -> None:
        bar = ctx.bar
        dt = datetime.fromtimestamp(bar.time, tz=UTC)
        day_key = (dt.year, dt.month, dt.day)
        hour = dt.hour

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
        if hour < 7 or hour > 16 or day_key not in self._asia_high:
            return

        atr = self._atr[ctx.idx]
        if math.isnan(atr) or atr <= 0:
            return

        ah = self._asia_high[day_key]
        al = self._asia_low[day_key]
        asia_range = ah - al
        if asia_range <= 0.3 * atr or asia_range > float(self.params["max_asia_atr"]) * atr:
            return

        total_range = bar.high - bar.low
        if total_range <= 1e-12:
            return

        min_wick = float(self.params["min_wick_ratio"])
        min_sl = max(atr, bar.close * 0.001) * float(self.params["atr_sl_mult"])
        rr = float(self.params["rr_ratio"])

        lower_wick = min(bar.open, bar.close) - bar.low
        upper_wick = bar.high - max(bar.open, bar.close)

        # Quét đáy phiên Á rồi đóng nến quay ngược lên trong biên -> LONG
        if bar.low < al and bar.close > al and (lower_wick / total_range) >= min_wick:
            self._traded_days.add(day_key)
            sl = min(bar.low - 0.25 * atr, bar.close - min_sl)
            sl_dist = bar.close - sl
            ctx.log(f"AsiaSweep LONG low={bar.low:.5f} < al={al:.5f}")
            ctx.buy(sl=sl, tp=bar.close + sl_dist * rr, tag="asia_sweep_long")
        # Quét đỉnh phiên Á rồi đóng nến quay ngược xuống trong biên -> SHORT
        elif bar.high > ah and bar.close < ah and (upper_wick / total_range) >= min_wick:
            self._traded_days.add(day_key)
            sl = max(bar.high + 0.25 * atr, bar.close + min_sl)
            sl_dist = sl - bar.close
            ctx.log(f"AsiaSweep SHORT high={bar.high:.5f} > ah={ah:.5f}")
            ctx.sell(sl=sl, tp=bar.close - sl_dist * rr, tag="asia_sweep_short")
