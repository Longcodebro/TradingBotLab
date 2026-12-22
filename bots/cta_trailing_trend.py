import math
from collections.abc import Sequence

from core.indicators import compute_atr
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext
from features.structure import compute_donchian


class CtaTrailingTrendStrategy(BaseStrategy):
    """Bot 7 (CTA): Donchian Breakout không khóa TP, nuôi lãi dài bằng Chandelier Trail."""

    id = "cta_trailing_trend"
    name = "CTA Trailing Trend"
    description = "Phá vỡ kênh Donchian, cắt lỗ cứng theo ATR và nuôi sóng dài bằng Trailing Stop."
    params_schema = [
        ParamSpec("entry_period", "int", 20, min=10, max=100, step=5, label="Entry Donchian"),
        ParamSpec("exit_period", "int", 10, min=5, max=50, step=5, label="Exit Donchian"),
        ParamSpec("atr_sl_mult", "float", 2.0, min=1.0, max=5.0, step=0.25, label="Hard SL ATR"),
        ParamSpec(
            "trail_atr_mult", "float", 2.5, min=1.0, max=6.0, step=0.25, label="Chandelier ATR"
        ),
    ]

    def prepare(self, bars: Sequence[Bar]) -> None:
        self._entry_hi, self._entry_lo = compute_donchian(bars, int(self.params["entry_period"]))
        self._exit_hi, self._exit_lo = compute_donchian(bars, int(self.params["exit_period"]))
        self._atr = compute_atr(bars, 14)
        self._peak_price: float | None = None

    def on_bar(self, ctx: StrategyContext) -> None:
        i = ctx.idx
        bar = ctx.bar
        atr = self._atr[i]
        e_hi = self._entry_hi[i]
        e_lo = self._entry_lo[i]
        x_hi = self._exit_hi[i]
        x_lo = self._exit_lo[i]
        if any(math.isnan(v) for v in (atr, e_hi, e_lo, x_hi, x_lo)) or atr <= 0:
            return

        trail_mult = float(self.params["trail_atr_mult"])

        # Quản lý lệnh đang mở bằng Chandelier Trailing + Donchian Exit (để nuôi fat-tail)
        if ctx.has_open_position:
            if ctx.position_side == "long":
                self._peak_price = (
                    bar.high if self._peak_price is None else max(self._peak_price, bar.high)
                )
                trail_stop = max(self._peak_price - trail_mult * atr, x_lo)
                if bar.close < trail_stop:
                    self._peak_price = None
                    ctx.close_position(tag="cta_trail_exit_long")
            elif ctx.position_side == "short":
                self._peak_price = (
                    bar.low if self._peak_price is None else min(self._peak_price, bar.low)
                )
                trail_stop = min(self._peak_price + trail_mult * atr, x_hi)
                if bar.close > trail_stop:
                    self._peak_price = None
                    ctx.close_position(tag="cta_trail_exit_short")
            return

        # Không có lệnh -> reset đỉnh/đáy trailing
        self._peak_price = None
        sl_dist = max(atr, bar.close * 0.001) * float(self.params["atr_sl_mult"])

        if bar.close > e_hi:
            self._peak_price = bar.high
            ctx.log(f"CTA LONG close={bar.close:.5f} > {e_hi:.5f}")
            ctx.buy(sl=bar.close - sl_dist, tp=None, tag="cta_long")
        elif bar.close < e_lo:
            self._peak_price = bar.low
            ctx.log(f"CTA SHORT close={bar.close:.5f} < {e_lo:.5f}")
            ctx.sell(sl=bar.close + sl_dist, tp=None, tag="cta_short")
