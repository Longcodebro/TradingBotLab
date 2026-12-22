"""Mô phỏng sinh tồn Prop Firm: Dual-Speed 5-Asset CTA + RiskGuard + Phí Swap + Monte Carlo."""

import json
import random
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from bots.connors_rsi2 import ConnorsRsi2PullbackStrategy
from bots.cta_trailing_trend import CtaTrailingTrendStrategy
from core.cost_model import CostModel
from core.risk_guard import RiskGuardConfig, compute_risk_multiplier, estimate_overnight_swap_cost
from core.strategy_base import BaseStrategy
from datasets.loader import load_bars_from_csv
from datasets.splitter import split_chronological
from evaluation.runner import build_backtest_config, run_single_backtest
from evaluation.walk_forward import RAW_DIR, REPORTS_DIR


@dataclass(frozen=True)
class SurvivalLeg:
    label: str
    symbol: str
    csv_name: str
    bot_cls: type[BaseStrategy]
    params: dict[str, int | float | bool]
    risk_pct: float


# Danh mục Sinh Tồn 2 Trụ Cột (Dual-Pillar Institutional Portfolio):
# - Trụ 1 (Fat-Tail Trend): Dual-Speed Turtle 1983 (20/10 + 55/20) trên XAU, BTC, OIL, JPY, NAS
# - Trụ 2 (High-WR Pullback): Connors RSI(2) 2008 trên 2 tài sản có drift tăng dài hạn (NAS100, BTC)
# Toàn bộ chọn thuần từ Train 70% (2016-2023) với tham số sách giáo khoa gốc (0% curve-fit)
_CTA = CtaTrailingTrendStrategy
_RSI2 = ConnorsRsi2PullbackStrategy
_S1: dict[str, int | float | bool] = {"entry_period": 20, "exit_period": 10}
_S2: dict[str, int | float | bool] = {"entry_period": 55, "exit_period": 20, "trail_atr_mult": 3.0}

SURVIVAL_PORTFOLIO_LEGS: list[SurvivalLeg] = [
    SurvivalLeg("XAU_CTA_20", "XAUUSDm", "XAUUSD_1d_yahoo.csv", _CTA, _S1, 0.60),
    SurvivalLeg("XAU_CTA_55", "XAUUSDm", "XAUUSD_1d_yahoo.csv", _CTA, _S2, 0.55),
    SurvivalLeg("BTC_CTA_20", "BTCUSDm", "BTCUSD_1d_yahoo.csv", _CTA, _S1, 0.60),
    SurvivalLeg("BTC_CTA_55", "BTCUSDm", "BTCUSD_1d_yahoo.csv", _CTA, _S2, 0.55),
    SurvivalLeg("OIL_CTA_20", "USOILm", "USOIL_1d_yahoo.csv", _CTA, _S1, 0.55),
    SurvivalLeg("OIL_CTA_55", "USOILm", "USOIL_1d_yahoo.csv", _CTA, _S2, 0.50),
    SurvivalLeg("JPY_CTA_20", "USDJPYm", "USDJPY_1d_yahoo.csv", _CTA, _S1, 0.50),
    SurvivalLeg("JPY_CTA_55", "USDJPYm", "USDJPY_1d_yahoo.csv", _CTA, _S2, 0.50),
    SurvivalLeg("NAS_CTA_55", "NAS100m", "NAS100_1d_yahoo.csv", _CTA, _S2, 0.50),
    SurvivalLeg("NAS_RSI2", "NAS100m", "NAS100_1d_yahoo.csv", _RSI2, {}, 1.00),
    SurvivalLeg("BTC_RSI2", "BTCUSDm", "BTCUSD_1d_yahoo.csv", _RSI2, {}, 0.90),
]


def simulate_survival_portfolio(
    legs: list[SurvivalLeg] | None = None,
    split_mode: str = "oos",
    cost_mult: float = 1.0,
    annual_swap_rate: float = 0.0,
    use_risk_guard: bool = True,
    initial_capital: float = 10_000.0,
) -> dict[str, Any]:
    active_legs = legs or SURVIVAL_PORTFOLIO_LEGS
    leg_rows: list[dict[str, Any]] = []
    # (exit_ts, entry_ts, raw_pnl, notional_usd, label)
    raw_events: list[tuple[int, int, float, float, str]] = []
    min_ts: int | None = None
    max_ts: int | None = None

    for leg in active_legs:
        bars = load_bars_from_csv(RAW_DIR / leg.csv_name)
        split = split_chronological(bars, train_ratio=0.7, purge_bars=20)
        chunk = split.oos if split_mode == "oos" else split.train
        if chunk:
            min_ts = chunk[0].time if min_ts is None else min(min_ts, chunk[0].time)
            max_ts = chunk[-1].time if max_ts is None else max(max_ts, chunk[-1].time)

        base_cfg = build_backtest_config(leg.symbol)
        cm = base_cfg.cost_model
        cfg = replace(
            base_cfg,
            initial_capital=initial_capital,
            sizing_value=leg.risk_pct,
            cost_model=CostModel(
                commission_rate=cm.commission_rate * cost_mult,
                slippage_bps=cm.slippage_bps * cost_mult,
                spread=cm.spread * cost_mult,
            ),
        )
        res = run_single_backtest(
            chunk, leg.bot_cls(dict(leg.params)), symbol=leg.symbol, config=cfg
        )
        m = res.metrics
        leg_rows.append(
            {
                "label": leg.label,
                "symbol": leg.symbol,
                "risk_pct": leg.risk_pct,
                "trades": m.total_trades,
                "net_pct": round(m.net_profit_pct, 2),
                "pf": round(m.profit_factor, 2),
                "wr": round(m.win_rate, 1),
                "dd_pct": round(m.max_drawdown_pct, 2),
            }
        )
        for tr in res.trades:
            notional = abs(tr.entry_price * tr.qty)
            # Với USDJPY (quote bằng JPY), quy đổi xấp xỉ notional sang USD để tính swap chuẩn
            if "JPY" in leg.symbol and tr.entry_price > 50.0:
                notional = notional / tr.entry_price
            raw_events.append((tr.exit_time, tr.entry_time, tr.pnl_net, notional, leg.label))

    # Để hoàn toàn causal với RiskGuard: hệ số scale lệnh phải được khóa tại thời điểm ENTRY!
    # Tạo dòng sự kiện thời gian gồm cả ENTRY (khóa risk_mult) và EXIT (cập nhật equity)
    n_trades = len(raw_events)
    timeline: list[tuple[int, int, int]] = []  # (ts, event_type 0=entry/1=exit, trade_idx)
    for idx, (ex_ts, en_ts, _pnl, _notional, _lbl) in enumerate(raw_events):
        timeline.append((en_ts, 0, idx))
        timeline.append((ex_ts, 1, idx))
    timeline.sort(key=lambda x: (x[0], x[1]))

    guard_cfg = RiskGuardConfig()
    locked_mult: dict[int, float] = {}
    equity = initial_capital
    peak = initial_capital
    max_dd_pct = 0.0
    daily_start: dict[str, float] = {}
    daily_pnl: dict[str, float] = {}
    monthly_pnl: dict[str, float] = {}
    yearly_pnl: dict[str, float] = {}
    realized_pnls: list[float] = []
    total_swap_paid = 0.0
    throttled_count = 0

    for ts, ev_type, idx in timeline:
        dt = datetime.fromtimestamp(ts, tz=UTC)
        d_key = dt.strftime("%Y-%m-%d")
        if d_key not in daily_start:
            daily_start[d_key] = equity

        if ev_type == 0:
            mult = (
                compute_risk_multiplier(equity, peak, daily_start[d_key], guard_cfg)
                if use_risk_guard
                else 1.0
            )
            if mult < 1.0:
                throttled_count += 1
            locked_mult[idx] = mult
        else:
            ex_ts, en_ts, raw_pnl, notional, _lbl = raw_events[idx]
            mult = locked_mult.get(idx, 1.0)
            if mult <= 0.0:
                continue
            swap_cost = estimate_overnight_swap_cost(
                notional_usd=notional * mult,
                hold_seconds=max(0, ex_ts - en_ts),
                annual_financing_rate=annual_swap_rate,
            )
            total_swap_paid += swap_cost
            adj_pnl = raw_pnl * mult - swap_cost
            realized_pnls.append(adj_pnl)

            m_key = dt.strftime("%Y-%m")
            y_key = dt.strftime("%Y")
            daily_pnl[d_key] = daily_pnl.get(d_key, 0.0) + adj_pnl
            monthly_pnl[m_key] = monthly_pnl.get(m_key, 0.0) + adj_pnl
            yearly_pnl[y_key] = yearly_pnl.get(y_key, 0.0) + adj_pnl

            equity += adj_pnl
            peak = max(peak, equity)
            dd_pct = (peak - equity) / peak * 100.0 if peak > 0 else 0.0
            max_dd_pct = max(max_dd_pct, dd_pct)

    worst_daily_pct = 0.0
    for d_key, pnl_sum in daily_pnl.items():
        if pnl_sum < 0:
            worst_daily_pct = max(
                worst_daily_pct, abs(pnl_sum) / max(daily_start[d_key], 1.0) * 100.0
            )

    gross_win = sum(p for p in realized_pnls if p > 0)
    gross_loss = sum(abs(p) for p in realized_pnls if p < 0)
    wins = sum(1 for p in realized_pnls if p > 0)
    net_pct = (equity - initial_capital) / initial_capital * 100.0
    pf = (gross_win / gross_loss) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)
    wr = (wins / len(realized_pnls) * 100.0) if realized_pnls else 0.0
    months_span = max(((max_ts or 0) - (min_ts or 0)) / (86400.0 * 30.44), 1.0)
    avg_monthly_pct = net_pct / months_span
    pos_mos = sum(1 for v in monthly_pnl.values() if v > 0)

    # Monte Carlo 1,000 kịch bản (12 tháng hoạt động quỹ) từ phân phối tháng OOS thực tế
    mc = _run_12m_monte_carlo(
        list(monthly_pnl.values()), initial_capital=initial_capital, n_sims=1000
    )

    return {
        "split": split_mode.upper(),
        "cost_mult": cost_mult,
        "annual_swap_rate": annual_swap_rate,
        "use_risk_guard": use_risk_guard,
        "total_trades": len(realized_pnls),
        "throttled_entries": throttled_count,
        "total_swap_usd": round(total_swap_paid, 2),
        "net_pct": round(net_pct, 2),
        "pf": round(pf, 2),
        "win_rate_pct": round(wr, 1),
        "max_dd_pct": round(max_dd_pct, 2),
        "worst_daily_loss_pct": round(worst_daily_pct, 2),
        "months_span": round(months_span, 1),
        "avg_monthly_pct": round(avg_monthly_pct, 2),
        "positive_months": f"{pos_mos}/{len(monthly_pnl)}",
        "prop_firm_pass": net_pct >= 8.0 and worst_daily_pct < 5.0 and max_dd_pct < 10.0,
        "yearly_pnl_usd": {k: round(v, 2) for k, v in sorted(yearly_pnl.items())},
        "monte_carlo_12m": mc,
        "payout_projections_80pct_split": {
            "burn_target_usd_per_mo": 110.0,
            "acct_10k_usd_per_mo": round(10_000 * (avg_monthly_pct / 100.0) * 0.80, 2),
            "acct_25k_usd_per_mo": round(25_000 * (avg_monthly_pct / 100.0) * 0.80, 2),
            "acct_50k_usd_per_mo": round(50_000 * (avg_monthly_pct / 100.0) * 0.80, 2),
            "acct_100k_usd_per_mo": round(100_000 * (avg_monthly_pct / 100.0) * 0.80, 2),
        },
        "legs": leg_rows,
        "source_trades_count": n_trades,
    }


def _run_12m_monte_carlo(
    monthly_pnls: list[float],
    initial_capital: float = 10_000.0,
    n_sims: int = 1000,
) -> dict[str, float]:
    """Bootstrap 1,000 năm giao dịch (12 tháng/năm) để đo xác suất cháy quỹ (<10% DD)."""
    if not monthly_pnls:
        return {"survival_prob_pct": 0.0, "median_annual_pct": 0.0, "p95_max_dd_pct": 0.0}
    rng = random.Random(42)
    survived = 0
    annual_returns: list[float] = []
    max_dds: list[float] = []

    for _ in range(n_sims):
        eq = initial_capital
        pk = initial_capital
        mdd = 0.0
        breached = False
        for _m in range(12):
            pnl = rng.choice(monthly_pnls)
            eq += pnl
            pk = max(pk, eq)
            dd = (pk - eq) / pk * 100.0 if pk > 0 else 0.0
            mdd = max(mdd, dd)
            if dd >= 10.0:
                breached = True
        if not breached:
            survived += 1
        annual_returns.append((eq - initial_capital) / initial_capital * 100.0)
        max_dds.append(mdd)

    annual_returns.sort()
    max_dds.sort()
    return {
        "survival_prob_pct": round(survived / n_sims * 100.0, 1),
        "median_annual_pct": round(annual_returns[n_sims // 2], 2),
        "p25_annual_pct": round(annual_returns[n_sims // 4], 2),
        "p95_max_dd_pct": round(max_dds[int(n_sims * 0.95)], 2),
    }


def run_full_survival_study() -> dict[str, Any]:
    report = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "train_7y_1x_swapfree": simulate_survival_portfolio(
            split_mode="train", cost_mult=1.0, annual_swap_rate=0.0, use_risk_guard=True
        ),
        "oos_3y_1x_swapfree_exness": simulate_survival_portfolio(
            split_mode="oos", cost_mult=1.0, annual_swap_rate=0.0, use_risk_guard=True
        ),
        "oos_3y_1x_with_swap_ftmo": simulate_survival_portfolio(
            split_mode="oos", cost_mult=1.0, annual_swap_rate=0.035, use_risk_guard=True
        ),
        "oos_3y_2x_stress_with_swap": simulate_survival_portfolio(
            split_mode="oos", cost_mult=2.0, annual_swap_rate=0.035, use_risk_guard=True
        ),
    }
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "survival_study_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    return report


def _print_case(title: str, d: dict[str, Any]) -> None:
    mc = d["monte_carlo_12m"]
    pay = d["payout_projections_80pct_split"]
    print(f"\n=== {title} ===")
    print(
        f"  Trades={d['total_trades']} (Throttled={d['throttled_entries']}) | "
        f"Net={d['net_pct']:+.2f}% | PF={d['pf']:.2f} | WR={d['win_rate_pct']:.1f}% | "
        f"MaxDD={d['max_dd_pct']:.2f}% | WorstDay={d['worst_daily_loss_pct']:.2f}% | "
        f"SwapPaid=${d['total_swap_usd']}"
    )
    print(
        f"  Avg/Mo={d['avg_monthly_pct']:+.2f}% ({d['positive_months']} pos mos) | "
        f"MC 12m Survival={mc['survival_prob_pct']}% | "
        f"MC Median/Yr={mc['median_annual_pct']:+.2f}% | "
        f"MC P95 DD={mc['p95_max_dd_pct']:.2f}%"
    )
    print(
        f"  80% Payout/Mo vs $110 burn: $10k=${pay['acct_10k_usd_per_mo']} | "
        f"$25k=${pay['acct_25k_usd_per_mo']} | $50k=${pay['acct_50k_usd_per_mo']} | "
        f"$100k=${pay['acct_100k_usd_per_mo']}"
    )
    print(f"  Yearly PnL ($10k): {d['yearly_pnl_usd']}")


if __name__ == "__main__":
    rep = run_full_survival_study()
    _print_case("TRAIN 7Y (2017-2023) | 2-PILLAR + RISK GUARD", rep["train_7y_1x_swapfree"])
    _print_case("OOS 3Y (2024-2026) | 1x SWAP-FREE (EXNESS)", rep["oos_3y_1x_swapfree_exness"])
    _print_case("OOS 3Y (2024-2026) | 1x + 3.5%/YR SWAP (FTMO)", rep["oos_3y_1x_with_swap_ftmo"])
    _print_case("OOS 3Y (2024-2026) | 2x STRESS + SWAP", rep["oos_3y_2x_stress_with_swap"])
