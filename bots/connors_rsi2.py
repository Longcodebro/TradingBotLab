import math
from collections.abc import Sequence

from core.indicators import compute_atr, compute_rsi, compute_sma
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext


class ConnorsRsi2PullbackStrategy(BaseStrategy):
    """Bot 8 (Larry Connors 2008): Mua nhịp nhúng quá bán RSI(2) trong xu hướng tăng SMA(200)."""

    id = "connors_rsi2"
    name = "Connors RSI(2) Pullback"
    description = "Mua khi Close > SMA(200) và RSI(2) <= ngưỡng quá bán, thoát khi Close > SMA(5)."
    params_schema = [
        ParamSpec("sma_trend", "int", 200, min=100, max=300, step=20, label="SMA Macro Trend"),
        ParamSpec("sma_exit", "int", 5, min=3, max=15, step=1, label="SMA Quick Exit"),
        ParamSpec("rsi_entry", "float", 10.0, min=5.0, max=25.0, step=5.0, label="RSI(2) Entry"),
        ParamSpec("atr_sl_mult", "float", 2.5, min=1.0, max=5.0, step=0.25, label="Hard SL ATR"),
    ]

    def prepare(self, bars: Sequence[Bar]) -> None:
        self._sma_trend = compute_sma(bars, int(self.params["sma_trend"]))
        self._sma_exit = compute_sma(bars, int(self.params["sma_exit"]))
        self._rsi2 = compute_rsi(bars, 2)
        self._atr = compute_atr(bars, 14)

    def on_bar(self, ctx: StrategyContext) -> None:
        i = ctx.idx
        bar = ctx.bar
        st = self._sma_trend[i]
        sx = self._sma_exit[i]
        r2 = self._rsi2[i]
        atr = self._atr[i]
        if any(math.isnan(v) for v in (st, sx, r2, atr)) or atr <= 0:
            return

        if ctx.has_open_position:
            if ctx.position_side == "long" and bar.close > sx:
                ctx.close_position(tag="rsi2_sma_exit_long")
            return

        rsi_thr = float(self.params["rsi_entry"])
        sl_dist = max(atr, bar.close * 0.001) * float(self.params["atr_sl_mult"])

        # Chỉ mua nhịp chỉnh ngắn hạn trên nền xu hướng tăng dài hạn (tránh bắt dao rơi bear market)
        if bar.close > st and r2 <= rsi_thr:
            ctx.log(f"ConnorsRSI2 LONG close={bar.close:.2f} rsi2={r2:.1f}")
            ctx.buy(sl=bar.close - sl_dist, tp=None, tag="rsi2_long")
