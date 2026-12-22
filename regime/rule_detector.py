import math
from collections.abc import Sequence

from core.models import Bar
from features.mean_reversion import compute_rolling_hurst
from features.mtf import compute_htf_context
from features.trend_strength import compute_adx, compute_ema_slope
from features.volatility import compute_atr_percentile
from regime.labels import RegimeState


class RuleBasedRegimeDetector:
    """Bộ phân loại trạng thái thị trường giải thích được, hỗ trợ lọc đa khung (H4+H1 causal)."""

    def __init__(
        self,
        adx_trend_threshold: float = 25.0,
        hurst_trend_threshold: float = 0.52,
        hurst_range_threshold: float = 0.48,
        extreme_vol_pct: float = 95.0,
        use_htf: bool = False,
        htf_seconds: int = 14400,
    ) -> None:
        self.adx_trend_threshold = adx_trend_threshold
        self.hurst_trend_threshold = hurst_trend_threshold
        self.hurst_range_threshold = hurst_range_threshold
        self.extreme_vol_pct = extreme_vol_pct
        self.use_htf = use_htf
        self.htf_seconds = htf_seconds

    def detect_series(self, bars: Sequence[Bar]) -> list[RegimeState]:
        adx = compute_adx(bars, period=14)
        slope = compute_ema_slope(bars, period=50, lookback=5)
        atr_pct = compute_atr_percentile(bars, atr_period=14, window=100)
        hurst = compute_rolling_hurst(bars, window=100)

        htf_bias: list[int] | None = None
        htf_adx: list[float] | None = None
        if self.use_htf:
            htf_bias, htf_adx = compute_htf_context(bars, tf_seconds=self.htf_seconds)

        out: list[RegimeState] = []
        for i in range(len(bars)):
            if any(math.isnan(x) for x in (adx[i], slope[i], atr_pct[i])):
                out.append(RegimeState.NO_TRADE)
                continue

            # Biến động cực đoan (tin mạnh / flash crash) -> đứng ngoài bảo vệ vốn Prop Firm
            if atr_pct[i] >= self.extreme_vol_pct:
                out.append(RegimeState.NO_TRADE)
                continue

            if self.use_htf and htf_bias is not None and htf_adx is not None:
                hb = htf_bias[i]
                ha = htf_adx[i]
                if math.isnan(ha):
                    out.append(RegimeState.NO_TRADE)
                    continue
                # Đa khung Top-Down: H4 định hướng xu hướng, H1 đồng thuận -> vào Trend
                if hb == 1 and ha >= 20.0 and slope[i] >= 0:
                    out.append(RegimeState.TREND_UP)
                elif hb == -1 and ha >= 20.0 and slope[i] <= 0:
                    out.append(RegimeState.TREND_DOWN)
                elif ha < 22.0 and adx[i] < self.adx_trend_threshold:
                    out.append(RegimeState.RANGE)
                else:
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
