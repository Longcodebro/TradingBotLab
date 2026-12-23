"""Chiến lược 2: Trend Pullback + RSI Confirmation + Dynamic SL/TP (Breakeven + Trailing)."""

import math

from core.indicators import compute_atr, compute_ema, compute_rsi
from core.models import Bar, OrderSignal


class TrendPullbackDynamicStrategy:
    def __init__(
        self,
        sl_atr_mult: float = 1.5,
        tp_r_mult: float = 3.0,
        trail_atr_mult: float = 1.8,
    ) -> None:
        self.sl_atr_mult = sl_atr_mult
        self.tp_r_mult = tp_r_mult
        self.trail_atr_mult = trail_atr_mult
        self.name = "TrendPullback_DynSLTP"
        self._ema20: list[float] = []
        self._ema50: list[float] = []
        self._ema200: list[float] = []
        self._rsi: list[float] = []
        self._atr: list[float] = []

    def prepare(self, bars: list[Bar]) -> None:
        closes = [b.close for b in bars]
        self._ema20 = compute_ema(closes, 20)
        self._ema50 = compute_ema(closes, 50)
        self._ema200 = compute_ema(closes, 200)
        self._rsi = compute_rsi(closes, 14)
        self._atr = compute_atr(bars, 14)

    def on_bar(self, idx: int, bars: list[Bar]) -> OrderSignal | None:
        if idx < 201:
            return None
        e20, e50, e200 = self._ema20[idx], self._ema50[idx], self._ema200[idx]
        rsi, rsi_prev = self._rsi[idx], self._rsi[idx - 1]
        atr = self._atr[idx]
        if any(math.isnan(v) for v in (e20, e50, e200, rsi, rsi_prev, atr)) or atr <= 0:
            return None

        b = bars[idx]
        sl_dist = max(atr * self.sl_atr_mult, b.close * 0.001)
        tp_dist = sl_dist * self.tp_r_mult
        # Xu hướng tăng rõ + hồi về dưới EMA20 + RSI bật lên qua 45 + nến đóng xanh
        if e20 > e50 > e200 and b.low <= e20 and rsi_prev < 45.0 <= rsi and b.close > b.open:
            return OrderSignal(
                side=1,
                sl_dist=sl_dist,
                tp_dist=tp_dist,
                be_trigger_r=1.0,
                trail_atr_mult=self.trail_atr_mult,
                trail_start_r=1.2,
            )
        if e20 < e50 < e200 and b.high >= e20 and rsi_prev > 55.0 >= rsi and b.close < b.open:
            return OrderSignal(
                side=-1,
                sl_dist=sl_dist,
                tp_dist=tp_dist,
                be_trigger_r=1.0,
                trail_atr_mult=self.trail_atr_mult,
                trail_start_r=1.2,
            )
        return None
