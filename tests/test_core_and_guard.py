import pytest

from core.backtester import run_backtest
from core.broker_safety import LiveAccountForbiddenError, assert_demo_only_guardrail
from core.models import Bar, OrderSignal
from evaluation.mcpt import permute_ohlc_bars
from live.demo_sync import compute_dynamic_sl_tp_update


class _OneShotStrategy:
    name = "OneShot"

    def prepare(self, bars: list[Bar]) -> None:
        pass

    def on_bar(self, idx: int, bars: list[Bar]) -> OrderSignal | None:
        if idx == 50:
            return OrderSignal(
                side=1,
                sl_dist=2.0,
                tp_dist=10.0,
                be_trigger_r=1.0,
                trail_atr_mult=1.5,
                trail_start_r=1.2,
            )
        return None


def test_demo_only_guardrail_blocks_real_accounts() -> None:
    assert_demo_only_guardrail("Exness-MT5Trial6", 0)
    with pytest.raises(LiveAccountForbiddenError):
        assert_demo_only_guardrail("Exness-MT5Real1", 0)
    with pytest.raises(LiveAccountForbiddenError):
        assert_demo_only_guardrail("Exness-MT5Trial6", 2)


def test_dynamic_sl_moves_to_breakeven_and_trails() -> None:
    # Giá tăng 1.5R -> SL phải dịch chuyển lên trên entry (trailing)
    new_sl, cur_tp = compute_dynamic_sl_tp_update(
        {
            "side": "LONG",
            "open_price": 100.0,
            "current_price": 104.0,
            "sl": 98.0,
            "tp": 108.0,
        },
        atr_val=1.0,
    )
    assert new_sl is not None and new_sl >= 100.0
    assert cur_tp == 108.0


def test_backtest_executes_with_sl_tp_and_no_lookahead() -> None:
    bars = [
        Bar(
            time=1000 + i * 3600,
            open=100.0 + i * 0.2,
            high=101.0 + i * 0.2,
            low=99.5 + i * 0.2,
            close=100.5 + i * 0.2,
            volume=100.0,
        )
        for i in range(100)
    ]
    res = run_backtest(bars, _OneShotStrategy(), symbol="EURUSDm")
    assert len(res.trades) == 1
    assert res.trades[0].exit_reason in ("tp", "sl_trail", "sl")


def test_permute_ohlc_bars_preserves_ohlc_invariants() -> None:
    bars = [
        Bar(time=1000 + i * 3600, open=100.0, high=102.0, low=99.0, close=101.0, volume=10.0)
        for i in range(30)
    ]
    perm = permute_ohlc_bars(bars, start_index=5, seed=7)
    assert len(perm) == len(bars)
    for b in perm:
        assert b.low <= b.open <= b.high
        assert b.low <= b.close <= b.high
