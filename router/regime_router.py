from collections.abc import Sequence

from bots.session_breakout import SessionRangeBreakoutStrategy
from bots.volatility_breakout import VolatilityBreakoutStrategy
from core.models import Bar
from core.strategy_base import BaseStrategy, ParamSpec, StrategyContext
from regime.hysteresis import apply_hysteresis
from regime.labels import RegimeState
from regime.rule_detector import RuleBasedRegimeDetector


class RegimeRouterStrategy(BaseStrategy):
    """Meta-Strategy chọn bot theo Regime: Trend -> Session Breakout, Range -> Vol Breakout."""

    id = "regime_router"
    name = "Regime Router (Meta)"
    description = "Phân luồng Session Breakout (thuận Trend) & Volatility Breakout (từ Range)."
    params_schema = [
        ParamSpec("adx_threshold", "float", 25.0, min=15.0, max=40.0, step=1.0, label="ADX Trend"),
        ParamSpec("confirm_bars", "int", 3, min=1, max=10, step=1, label="Confirm Bars"),
        ParamSpec("extreme_vol_pct", "float", 95.0, min=80.0, max=99.0, step=1.0, label="Max ATR%"),
        ParamSpec("use_htf", "bool", False, label="Use H4 Context"),
    ]

    def __init__(
        self,
        params: dict[str, int | float | bool] | None = None,
        trend_bot: BaseStrategy | None = None,
        breakout_bot: BaseStrategy | None = None,
    ) -> None:
        super().__init__(params or {})
        self._detector = RuleBasedRegimeDetector(
            adx_trend_threshold=float(self.params["adx_threshold"]),
            extreme_vol_pct=float(self.params["extreme_vol_pct"]),
            use_htf=bool(self.params["use_htf"]),
        )
        self._trend_bot = trend_bot or SessionRangeBreakoutStrategy({})
        self._breakout_bot = breakout_bot or VolatilityBreakoutStrategy({})
        self._raw_regimes: list[RegimeState] = []
        self._regimes: list[RegimeState] = []

    def prepare(self, bars: Sequence[Bar]) -> None:
        self._raw_regimes = self._detector.detect_series(bars)
        self._regimes = apply_hysteresis(
            self._raw_regimes, min_confirm_bars=int(self.params["confirm_bars"])
        )
        self._trend_bot.prepare(bars)
        self._breakout_bot.prepare(bars)

    @property
    def regimes(self) -> list[RegimeState]:
        return self._regimes

    def on_bar(self, ctx: StrategyContext) -> None:
        # Không cắt ngang vị thế đang mở của bot cũ khi vừa đổi pha
        if ctx.has_open_position:
            return
        # Luôn cập nhật biên độ phiên Á cho trend_bot ngay cả khi đang ở NO_TRADE/RANGE
        if isinstance(self._trend_bot, SessionRangeBreakoutStrategy):
            from datetime import UTC, datetime

            dt = datetime.fromtimestamp(ctx.bar.time, tz=UTC)
            if 0 <= dt.hour <= 6:
                self._trend_bot.on_bar(ctx)
                return

        if self._raw_regimes[ctx.idx] == RegimeState.NO_TRADE:
            return

        state = self._regimes[ctx.idx]
        if state in (RegimeState.TREND_UP, RegimeState.TREND_DOWN):
            before = len(ctx._intents)
            self._trend_bot.on_bar(ctx)
            if len(ctx._intents) > before:
                wanted = "buy" if state == RegimeState.TREND_UP else "sell"
                ctx._intents[before:] = [
                    it for it in ctx._intents[before:] if it.action == wanted
                ]
        elif state == RegimeState.RANGE:
            self._breakout_bot.on_bar(ctx)
        # NO_TRADE: đứng ngoài bảo toàn vốn
