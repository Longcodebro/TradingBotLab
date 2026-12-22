import math
from collections.abc import Sequence
from datetime import UTC, datetime

from core.indicators import compute_atr
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext
from features.structure import compute_donchian


class LiquiditySweepStrategy(BaseStrategy):
    """Bot 3B (ICT/SMC): Quét thanh khoản qua đỉnh/đáy cũ rồi đóng nến rút chân quay lại."""

    id = "liquidity_sweep"
    name = "Liquidity Sweep (SMC)"
    description = (
        "Vào lệnh đảo chiều khi râu nến quét đỉnh/đáy cũ và rút chân (tránh mở phiên London)."
    )
    params_schema = [
        ParamSpec("swing_lookback", "int", 20, min=10, max=100, step=1, label="Swing Lookback"),
        ParamSpec(
            "wick_ratio", "float", 0.45, min=0.25, max=0.85, step=0.05, label="Min Wick Ratio"
        ),
        ParamSpec("atr_sl_mult", "float", 1.5, min=0.5, max=4.0, step=0.1, label="ATR SL Mult"),
        ParamSpec("rr_ratio", "float", 2.5, min=1.0, max=6.0, step=0.25, label="R:R Target"),
    ]

    def prepare(self, bars: Sequence[Bar]) -> None:
        self._prev_high, self._prev_low = compute_donchian(bars, int(self.params["swing_lookback"]))
        self._atr = compute_atr(bars, 14)

    def on_bar(self, ctx: StrategyContext) -> None:
        i = ctx.idx
        if ctx.has_open_position:
            return

        bar = ctx.bar
        # Tránh mở phiên London (07-11 UTC): pha mở rộng xu hướng thật, đánh ngược dễ bị quét SL
        hour_utc = datetime.fromtimestamp(bar.time, tz=UTC).hour
        if 7 <= hour_utc <= 11:
            return

        ph = self._prev_high[i]
        pl = self._prev_low[i]
        atr = self._atr[i]
        if any(math.isnan(x) for x in (ph, pl, atr)):
            return

        total_range = bar.high - bar.low
        if total_range <= 1e-12:
            return

        min_wick = float(self.params["wick_ratio"])
        min_sl = max(atr, bar.close * 0.001) * float(self.params["atr_sl_mult"])
        rr = float(self.params["rr_ratio"])

        lower_wick = min(bar.open, bar.close) - bar.low
        upper_wick = bar.high - max(bar.open, bar.close)

        # SSL Sweep: râu dưới quét thủng đáy cũ, đóng cửa quay lên trên đáy cũ
        if bar.low < pl and bar.close > pl and (lower_wick / total_range) >= min_wick:
            sl = min(bar.low - 0.25 * atr, bar.close - min_sl)
            sl_dist = bar.close - sl
            ctx.log(f"SSL Sweep LONG low={bar.low:.5f} < pl={pl:.5f}")
            ctx.buy(sl=sl, tp=bar.close + sl_dist * rr, tag="ssl_sweep_long")
        # BSL Sweep: râu trên quét vượt đỉnh cũ, đóng cửa quay xuống dưới đỉnh cũ
        elif bar.high > ph and bar.close < ph and (upper_wick / total_range) >= min_wick:
            sl = max(bar.high + 0.25 * atr, bar.close + min_sl)
            sl_dist = sl - bar.close
            ctx.log(f"BSL Sweep SHORT high={bar.high:.5f} > ph={ph:.5f}")
            ctx.sell(sl=sl, tp=bar.close - sl_dist * rr, tag="bsl_sweep_short")
