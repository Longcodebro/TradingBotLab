import math
from collections.abc import Sequence

from core.models import Bar
from features.mean_reversion import compute_rolling_hurst
from features.trend_strength import compute_adx, compute_ema_slope
from features.volatility import compute_atr_percentile
from regime.labels import RegimeState


class RuleBasedRegimeDetector:
    """Bộ phân loại trạng thái thị trường đơn giản, giải thích được (baseline trước ML)."""

    def __init__(
        self,
        adx_trend_threshold: float = 25.0,
        hurst_trend_threshold: float = 0.52,
        hurst_range_threshold: float = 0.48,
        extreme_vol_pct: float = 95.0,
    ) -> None:
        self.adx_trend_threshold = adx_trend_threshold
        self.hurst_trend_threshold = hurst_trend_threshold
        self.hurst_range_threshold = hurst_range_threshold
        self.extreme_vol_pct = extreme_vol_pct

    def detect_series(self, bars: Sequence[Bar]) -> list[RegimeState]:
        adx = compute_adx(bars, period=14)
        slope = compute_ema_slope(bars, period=50, lookback=5)
        atr_pct = compute_atr_percentile(bars, atr_period=14, window=100)
        hurst = compute_rolling_hurst(bars, window=100)

        out: list[RegimeState] = []
        for i in range(len(bars)):
            if any(math.isnan(x) for x in (adx[i], slope[i], atr_pct[i])):
                out.append(RegimeState.NO_TRADE)
                continue

            # Biến động cực đoan (tin mạnh / flash crash) -> đứng ngoài bảo vệ vốn Prop Firm
            if atr_pct[i] >= self.extreme_vol_pct:
                out.append(RegimeState.NO_TRADE)
                continue

            h = hurst[i]
            h_ok_trend = math.isnan(h) or h >= self.hurst_trend_threshold
            h_ok_range = math.isnan(h) or h <= self.hurst_range_threshold

            if adx[i] >= self.adx_trend_threshold and h_ok_trend:
                out.append(RegimeState.TREND_UP if slope[i] >= 0 else RegimeState.TREND_DOWN)
            elif adx[i] < self.adx_trend_threshold * 0.85 and h_ok_range:
                out.append(RegimeState.RANGE)
            else:
                out.append(RegimeState.NO_TRADE)
        return out
