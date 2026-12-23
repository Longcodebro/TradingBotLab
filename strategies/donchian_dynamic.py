"""Chiến lược 1: Donchian Breakout + Dynamic SL/TP (Breakeven 1.0R + Trailing ATR)."""

import math

from core.indicators import compute_atr, compute_donchian, compute_ema
from core.models import Bar, OrderSignal


class DonchianDynamicStrategy:
    def __init__(
        self,
        entry_period: int = 20,
        sl_atr_mult: float = 2.0,
        tp_r_mult: float = 4.0,
        trail_atr_mult: float = 2.0,
    ) -> None:
        self.entry_period = entry_period
        self.sl_atr_mult = sl_atr_mult
        self.tp_r_mult = tp_r_mult
        self.trail_atr_mult = trail_atr_mult
        self.name = f"Donchian_{entry_period}_DynSLTP"
        self._hi: list[float] = []
        self._lo: list[float] = []
        self._atr: list[float] = []
        self._ema50: list[float] = []
        self._ema200: list[float] = []

    def prepare(self, bars: list[Bar]) -> None:
        closes = [b.close for b in bars]
        self._hi, self._lo = compute_donchian(bars, self.entry_period)
        self._atr = compute_atr(bars, 14)
        self._ema50 = compute_ema(closes, 50)
        self._ema200 = compute_ema(closes, 200)

    def on_bar(self, idx: int, bars: list[Bar]) -> OrderSignal | None:
        if idx < max(self.entry_period, 200) + 1:
            return None
        atr = self._atr[idx]
        hi_prev = self._hi[idx - 1]
        lo_prev = self._lo[idx - 1]
        e50 = self._ema50[idx]
        e200 = self._ema200[idx]
        if any(math.isnan(v) for v in (atr, hi_prev, lo_prev, e50, e200)) or atr <= 0:
            return None

        c = bars[idx].close
        sl_dist = max(atr * self.sl_atr_mult, c * 0.001)
        tp_dist = sl_dist * self.tp_r_mult
        if c > hi_prev and e50 > e200:
            return OrderSignal(
                side=1,
                sl_dist=sl_dist,
                tp_dist=tp_dist,
                be_trigger_r=1.0,
                trail_atr_mult=self.trail_atr_mult,
                trail_start_r=1.2,
            )
        if c < lo_prev and e50 < e200:
            return OrderSignal(
                side=-1,
                sl_dist=sl_dist,
                tp_dist=tp_dist,
                be_trigger_r=1.0,
                trail_atr_mult=self.trail_atr_mult,
                trail_start_r=1.2,
            )
        return None
