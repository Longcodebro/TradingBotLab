"""Chiến lược 3: Volatility Squeeze Breakout + Dynamic SL/TP (Breakeven + Trailing)."""

import math

from core.indicators import compute_atr, compute_donchian, compute_ema
from core.models import Bar, OrderSignal


class SqueezeBreakoutDynamicStrategy:
    def __init__(
        self,
        lookback: int = 24,
        sl_atr_mult: float = 1.5,
        tp_r_mult: float = 3.5,
        trail_atr_mult: float = 2.0,
    ) -> None:
        self.lookback = lookback
        self.sl_atr_mult = sl_atr_mult
        self.tp_r_mult = tp_r_mult
        self.trail_atr_mult = trail_atr_mult
        self.name = f"SqueezeBreakout_{lookback}_DynSLTP"
        self._hi: list[float] = []
        self._lo: list[float] = []
        self._atr: list[float] = []
        self._ema100: list[float] = []

    def prepare(self, bars: list[Bar]) -> None:
        closes = [b.close for b in bars]
        self._hi, self._lo = compute_donchian(bars, self.lookback)
        self._atr = compute_atr(bars, 14)
        self._ema100 = compute_ema(closes, 100)

    def on_bar(self, idx: int, bars: list[Bar]) -> OrderSignal | None:
        if idx < max(self.lookback, 100) + 1:
            return None
        atr = self._atr[idx]
        hi_prev = self._hi[idx - 1]
        lo_prev = self._lo[idx - 1]
        e100 = self._ema100[idx]
        if any(math.isnan(v) for v in (atr, hi_prev, lo_prev, e100)) or atr <= 0:
            return None

        # Chỉ giao dịch khi biên độ hộp tích lũy đang nén (<= 4.5 * ATR)
        if (hi_prev - lo_prev) > 4.5 * atr:
            return None

        c = bars[idx].close
        sl_dist = max(atr * self.sl_atr_mult, c * 0.001)
        tp_dist = sl_dist * self.tp_r_mult
        if c > hi_prev and c > e100:
            return OrderSignal(
                side=1,
                sl_dist=sl_dist,
                tp_dist=tp_dist,
                be_trigger_r=1.0,
                trail_atr_mult=self.trail_atr_mult,
                trail_start_r=1.2,
            )
        if c < lo_prev and c < e100:
            return OrderSignal(
                side=-1,
                sl_dist=sl_dist,
                tp_dist=tp_dist,
                be_trigger_r=1.0,
                trail_atr_mult=self.trail_atr_mult,
                trail_start_r=1.2,
            )
        return None
