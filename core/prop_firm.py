from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class PropFirmRules:
    enabled: bool = False
    max_daily_loss_pct: float = 5.0
    max_total_dd_pct: float = 10.0
    profit_target_pct: float = 8.0


@dataclass(frozen=True, slots=True)
class PropFirmSummary:
    enabled: bool
    verdict: str  # "PASS" | "FAIL" | "IN_PROGRESS" | "DISABLED"
    max_daily_dd_pct: float
    max_overall_dd_pct: float
    final_return_pct: float
    target_reached: bool
    breaches: list[str] = field(default_factory=list)


class PropFirmEvaluator:
    """Đánh giá tiêu chí thi quỹ Prop Firm theo ngày UTC."""

    def __init__(self, initial_capital: float, rules: PropFirmRules) -> None:
        self._initial = initial_capital
        self._rules = rules
        self._peak_equity = initial_capital
        self._current_day: int | None = None
        self._day_start_equity = initial_capital
        self._worst_daily_dd_pct = 0.0
        self._worst_overall_dd_pct = 0.0
        self._latest_equity = initial_capital
        self._breaches: list[str] = []
        self._daily_breached = False
        self._total_breached = False

    def record(self, time_utc: int, equity: float) -> None:
        self._latest_equity = equity
        if not self._rules.enabled:
            return

        day_bucket = time_utc // 86400
        if self._current_day != day_bucket:
            self._current_day = day_bucket
            self._day_start_equity = equity

        self._peak_equity = max(self._peak_equity, equity)

        # Daily drawdown tính so với mốc vốn đầu ngày UTC (hoặc initial nếu lớn hơn)
        day_ref = max(self._day_start_equity, 1e-9)
        daily_dd = max(0.0, (day_ref - equity) / day_ref * 100.0)
        self._worst_daily_dd_pct = max(self._worst_daily_dd_pct, daily_dd)

        # Overall static drawdown so với vốn gốc (chuẩn FTMO/Prop Firm phổ biến)
        overall_dd = max(0.0, (self._initial - equity) / self._initial * 100.0)
        trail_dd = max(0.0, (self._peak_equity - equity) / self._peak_equity * 100.0)
        effective_dd = max(overall_dd, trail_dd)
        self._worst_overall_dd_pct = max(self._worst_overall_dd_pct, effective_dd)

        if not self._daily_breached and daily_dd >= self._rules.max_daily_loss_pct:
            self._daily_breached = True
            self._breaches.append(
                f"Daily Loss Breach: -{daily_dd:.2f}% (limit {self._rules.max_daily_loss_pct:.2f}%)"
            )

        if not self._total_breached and effective_dd >= self._rules.max_total_dd_pct:
            self._total_breached = True
            self._breaches.append(
                f"Max Total DD Breach: -{effective_dd:.2f}% "
                f"(limit {self._rules.max_total_dd_pct:.2f}%)"
            )

    def summarize(self) -> PropFirmSummary:
        ret_pct = (self._latest_equity - self._initial) / self._initial * 100.0
        if not self._rules.enabled:
            return PropFirmSummary(
                enabled=False,
                verdict="DISABLED",
                max_daily_dd_pct=0.0,
                max_overall_dd_pct=0.0,
                final_return_pct=round(ret_pct, 2),
                target_reached=False,
                breaches=[],
            )

        target_hit = ret_pct >= self._rules.profit_target_pct
        if self._breaches:
            verdict = "FAIL"
        elif target_hit:
            verdict = "PASS"
        else:
            verdict = "IN_PROGRESS"

        return PropFirmSummary(
            enabled=True,
            verdict=verdict,
            max_daily_dd_pct=round(self._worst_daily_dd_pct, 2),
            max_overall_dd_pct=round(self._worst_overall_dd_pct, 2),
            final_return_pct=round(ret_pct, 2),
            target_reached=target_hit,
            breaches=list(self._breaches),
        )
