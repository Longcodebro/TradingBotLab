from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RiskGuardConfig:
    """Cấu hình bảo vệ vốn thực chiến cho tài khoản Prop Firm (5% ngày / 10% tổng)."""

    dd_tier1_pct: float = 3.5
    dd_tier1_mult: float = 0.50
    dd_tier2_pct: float = 6.0
    dd_tier2_mult: float = 0.25
    max_daily_loss_brake_pct: float = 2.5


def compute_risk_multiplier(
    current_equity: float,
    peak_equity: float,
    daily_start_equity: float,
    cfg: RiskGuardConfig = RiskGuardConfig(),
) -> float:
    """Tính hệ số co giãn khối lượng lệnh hoàn toàn causal theo Drawdown thực tại."""
    if peak_equity <= 0 or daily_start_equity <= 0:
        return 0.0

    daily_loss_pct = max(0.0, (daily_start_equity - current_equity) / daily_start_equity * 100.0)
    if daily_loss_pct >= cfg.max_daily_loss_brake_pct:
        return 0.0

    dd_pct = max(0.0, (peak_equity - current_equity) / peak_equity * 100.0)
    if dd_pct >= cfg.dd_tier2_pct:
        return cfg.dd_tier2_mult
    if dd_pct >= cfg.dd_tier1_pct:
        return cfg.dd_tier1_mult
    return 1.0


def estimate_overnight_swap_cost(
    notional_usd: float,
    hold_seconds: int,
    annual_financing_rate: float = 0.045,
) -> float:
    """Ước lượng phí qua đêm (swap/financing) cho các quỹ không miễn phí swap."""
    if notional_usd <= 0 or hold_seconds <= 0 or annual_financing_rate <= 0:
        return 0.0
    days_held = hold_seconds / 86400.0
    if days_held < 0.5:
        return 0.0
    return notional_usd * (annual_financing_rate / 365.0) * days_held
