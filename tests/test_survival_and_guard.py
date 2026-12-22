import pytest

from bots.connors_rsi2 import ConnorsRsi2PullbackStrategy
from connector.exness_demo_sync import build_demo_sync_plan, verify_mt5_bridge_demo_account
from core.risk_guard import RiskGuardConfig, compute_risk_multiplier, estimate_overnight_swap_cost
from live.paper_daemon import (
    LiveAccountForbiddenError,
    assert_demo_only_guardrail,
    run_live_paper_cycle,
)


def test_prop_risk_guard_throttles_causally_by_drawdown_and_daily_brake() -> None:
    cfg = RiskGuardConfig(
        dd_tier1_pct=3.5,
        dd_tier1_mult=0.5,
        dd_tier2_pct=6.0,
        dd_tier2_mult=0.25,
        max_daily_loss_brake_pct=2.5,
    )
    assert compute_risk_multiplier(10_000.0, 10_000.0, 10_000.0, cfg) == 1.0
    assert compute_risk_multiplier(9_600.0, 10_000.0, 9_700.0, cfg) == 0.5
    assert compute_risk_multiplier(9_350.0, 10_000.0, 9_450.0, cfg) == 0.25
    # Phanh khẩn cấp lỗ ngày >= 2.5% -> khóa về 0.0x để không bao giờ chạm trần 5% ngày
    assert compute_risk_multiplier(9_740.0, 10_000.0, 10_000.0, cfg) == 0.0


def test_overnight_swap_estimator() -> None:
    assert estimate_overnight_swap_cost(10_000.0, 3600, 0.045) == 0.0
    cost_10d = estimate_overnight_swap_cost(20_000.0, 10 * 86400, 0.0365)
    assert cost_10d == pytest.approx(20.0, rel=1e-6)


def test_demo_only_guardrail_blocks_live_accounts() -> None:
    assert_demo_only_guardrail("LOCAL_PAPER", "LOCAL_PAPER_DEMO")
    assert_demo_only_guardrail("EXNESS_MT5_DEMO", "Exness-MT5Trial9")

    with pytest.raises(LiveAccountForbiddenError):
        assert_demo_only_guardrail("LIVE", "Exness-MT5Real12")

    with pytest.raises(LiveAccountForbiddenError):
        assert_demo_only_guardrail("EXNESS_MT5_DEMO", "Exness-MT5Real12")

    with pytest.raises(LiveAccountForbiddenError):
        assert_demo_only_guardrail("EXNESS_MT5_DEMO", "FTMO-Server2")


def test_connors_rsi2_has_max_four_params_and_live_paper_cycle_runs() -> None:
    bot = ConnorsRsi2PullbackStrategy({})
    assert len(bot.params_schema) <= 4
    status = run_live_paper_cycle(sync_network=False, virtual_prop_capital=50_000.0)
    assert "DEMO ONLY" in status["execution_mode"]
    assert status["survival_ledger"]["monthly_burn_usd"] == 110.0

    # Kiểm chứng MT5 Bridge Connector khóa cứng 2 lớp (server Demo/Trial + trade_mode == 0)
    verify_mt5_bridge_demo_account({"server": "Exness-MT5Trial9", "trade_mode": 0})
    with pytest.raises(LiveAccountForbiddenError):
        verify_mt5_bridge_demo_account({"server": "Exness-MT5Trial9", "trade_mode": 2})
    plan = build_demo_sync_plan(status, {"server": "Exness-MT5Trial9", "trade_mode": 0})
    assert plan["guardrail"] == "DEMO_ONLY_VERIFIED"
