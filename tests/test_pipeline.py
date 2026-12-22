from pathlib import Path

from bots.cta_trailing_trend import CtaTrailingTrendStrategy
from bots.donchian_trend import DonchianTrendStrategy
from bots.liquidity_sweep import LiquiditySweepStrategy
from bots.london_sweep import LondonSweepReversalStrategy
from bots.range_mean_reversion import RangeMeanReversionStrategy
from bots.session_breakout import SessionRangeBreakoutStrategy
from bots.trend_pullback import TrendPullbackStrategy
from bots.volatility_breakout import VolatilityBreakoutStrategy
from core.models import Bar
from evaluation.walk_forward import DEFAULT_SAMPLE_CSV, run_walk_forward_suite
from regime.hysteresis import apply_hysteresis
from regime.labels import RegimeState
from router.regime_router import RegimeRouterStrategy


def test_hysteresis_filters_short_regime_glitches() -> None:
    raw = [
        RegimeState.RANGE,
        RegimeState.RANGE,
        RegimeState.TREND_UP,  # nhiễu 1 nến -> phải giữ RANGE
        RegimeState.RANGE,
        RegimeState.TREND_UP,
        RegimeState.TREND_UP,
        RegimeState.TREND_UP,  # đủ 3 nến liên tiếp -> mới đổi sang TREND_UP
    ]
    confirmed = apply_hysteresis(raw, min_confirm_bars=3)
    assert confirmed == [
        RegimeState.RANGE,
        RegimeState.RANGE,
        RegimeState.RANGE,
        RegimeState.RANGE,
        RegimeState.RANGE,
        RegimeState.RANGE,
        RegimeState.TREND_UP,
    ]


def test_all_four_bots_and_router_instantiate_with_max_four_params() -> None:
    bots = [
        TrendPullbackStrategy({}),
        RangeMeanReversionStrategy({}),
        VolatilityBreakoutStrategy({}),
        LiquiditySweepStrategy({}),
        SessionRangeBreakoutStrategy({}),
        DonchianTrendStrategy({}),
        LondonSweepReversalStrategy({}),
        CtaTrailingTrendStrategy({}),
        RegimeRouterStrategy({}),
    ]
    for bot in bots:
        assert len(bot.params_schema) <= 4


def test_walk_forward_suite_end_to_end_on_sample_csv(tmp_path: Path) -> None:
    # Kiểm chứng chạy thật trên file dữ liệu mẫu Exness EURUSDm (tránh đụng OOS dữ liệu thật)
    summary = run_walk_forward_suite(csv_path=DEFAULT_SAMPLE_CSV)
    assert summary["symbol"] == "EURUSDm"
    assert summary["train_bars"] > 0
    assert summary["oos_bars"] > 0
    assert len(summary["rows"]) == 5
    reports_dir = Path(__file__).resolve().parent.parent / "evaluation" / "reports"
    report_file = reports_dir / summary["report_csv"]
    assert report_file.exists()


def test_bar_model_rejects_bad_ohlc() -> None:
    import pytest

    with pytest.raises(ValueError):
        Bar(time=1700000000, open=10.0, high=9.0, low=9.5, close=9.2, volume=1.0)
