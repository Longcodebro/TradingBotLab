from collections.abc import Sequence

from bots.liquidity_sweep import LiquiditySweepStrategy
from bots.range_mean_reversion import RangeMeanReversionStrategy
from bots.trend_pullback import TrendPullbackStrategy
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext
from regime.hysteresis import apply_hysteresis
from regime.labels import RegimeState
from regime.rule_detector import RuleBasedRegimeDetector


class RegimeRouterStrategy(BaseStrategy):
    """Meta-Strategy chọn đúng bot con theo trạng thái thị trường đã qua Hysteresis."""

    id = "regime_router"
    name = "Regime Router (Meta)"
    description = "Tự chọn Trend Pullback / Mean-Reversion / Sweep theo Regime + Hysteresis."
    params_schema = [
        ParamSpec("adx_threshold", "float", 25.0, min=15.0, max=40.0, step=1.0, label="ADX Trend"),
        ParamSpec("confirm_bars", "int", 3, min=1, max=10, step=1, label="Confirm Bars"),
        ParamSpec("extreme_vol_pct", "float", 95.0, min=80.0, max=99.0, step=1.0, label="Max ATR%"),
    ]

    def __init__(
        self,
        params: dict[str, int | float | bool] | None = None,
        trend_bot: BaseStrategy | None = None,
        range_bot: BaseStrategy | None = None,
        sweep_bot: BaseStrategy | None = None,
    ) -> None:
        super().__init__(params or {})
        self._detector = RuleBasedRegimeDetector(
            adx_trend_threshold=float(self.params["adx_threshold"]),
            extreme_vol_pct=float(self.params["extreme_vol_pct"]),
        )
        self._trend_bot = trend_bot or TrendPullbackStrategy({})
        self._range_bot = range_bot or RangeMeanReversionStrategy({})
        self._sweep_bot = sweep_bot or LiquiditySweepStrategy({})
        self._regimes: list[RegimeState] = []

    def prepare(self, bars: Sequence[Bar]) -> None:
        raw = self._detector.detect_series(bars)
        self._regimes = apply_hysteresis(raw, min_confirm_bars=int(self.params["confirm_bars"]))
        self._trend_bot.prepare(bars)
        self._range_bot.prepare(bars)
        self._sweep_bot.prepare(bars)

    @property
    def regimes(self) -> list[RegimeState]:
        return self._regimes

    def on_bar(self, ctx: StrategyContext) -> None:
        # Không cắt ngang vị thế đang mở của bot cũ khi vừa đổi pha
        if ctx.has_open_position:
            return
        state = self._regimes[ctx.idx]
        if state in (RegimeState.TREND_UP, RegimeState.TREND_DOWN):
            self._trend_bot.on_bar(ctx)
        elif state == RegimeState.RANGE:
            self._range_bot.on_bar(ctx)
            if not ctx._intents:
                self._sweep_bot.on_bar(ctx)
        # NO_TRADE: đứng ngoài bảo toàn vốn
