"""Đánh giá danh mục đa tài sản (Multi-Asset Prop Firm Portfolio) và Rolling OOS."""

import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from bots.donchian_trend import DonchianTrendStrategy
from bots.liquidity_sweep import LiquiditySweepStrategy
from bots.session_breakout import SessionRangeBreakoutStrategy
from bots.volatility_breakout import VolatilityBreakoutStrategy
from core.cost_model import CostModel
from core.strategy_base import BaseStrategy
from datasets.loader import load_bars_from_csv
from datasets.splitter import split_chronological
from evaluation.runner import build_backtest_config, run_single_backtest
from evaluation.walk_forward import RAW_DIR, REPORTS_DIR


@dataclass(frozen=True)
class PortfolioLeg:
    symbol: str
    csv_name: str
    bot_cls: type[BaseStrategy]
    risk_pct: float


# Danh mục 5 nhánh được chọn CHỈ từ kết quả Train 70% + Stress Test 2x (chưa chạm OOS)
DEFAULT_PORTFOLIO_LEGS: list[PortfolioLeg] = [
    PortfolioLeg("XAUUSDm", "XAUUSD_1h_yahoo.csv", SessionRangeBreakoutStrategy, 0.35),
    PortfolioLeg("XAUUSDm", "XAUUSD_1h_yahoo.csv", DonchianTrendStrategy, 0.35),
    PortfolioLeg("EURUSDm", "EURUSD_1h_yahoo.csv", SessionRangeBreakoutStrategy, 0.25),
    PortfolioLeg("GBPUSDm", "GBPUSD_1h_yahoo.csv", SessionRangeBreakoutStrategy, 0.25),
    PortfolioLeg("USDJPYm", "USDJPY_1h_yahoo.csv", DonchianTrendStrategy, 0.25),
]


def _simulate_combined_portfolio(
    legs: list[PortfolioLeg],
    split_mode: str = "oos",
    cost_mult: float = 1.0,
    initial_capital: float = 10_000.0,
) -> dict[str, Any]:
    """Gộp toàn bộ lệnh từ nhiều thị trường theo trình tự thời gian trên 1 tài khoản Prop Firm."""
    leg_summaries: list[dict[str, Any]] = []
    all_trades: list[tuple[int, int, float, str]] = []
    min_ts: int | None = None
    max_ts: int | None = None

    for leg in legs:
        path = RAW_DIR / leg.csv_name
        bars = load_bars_from_csv(path)
        split = split_chronological(bars, train_ratio=0.7, purge_bars=50)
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
        res = run_single_backtest(chunk, leg.bot_cls({}), symbol=leg.symbol, config=cfg)
        m = res.metrics
        leg_summaries.append(
            {
                "symbol": leg.symbol,
                "bot_id": leg.bot_cls.id,
                "risk_pct": leg.risk_pct,
                "trades": m.total_trades,
                "net_pct": round(m.net_profit_pct, 2),
                "pf": round(m.profit_factor, 2),
                "wr": round(m.win_rate, 1),
                "dd_pct": round(m.max_drawdown_pct, 2),
            }
        )
        for tr in res.trades:
            tag = f"{leg.symbol}:{leg.bot_cls.id}"
            all_trades.append((tr.exit_time, tr.entry_time, tr.pnl_net, tag))

    # Sắp xếp lệnh theo thời gian đóng lệnh để đo Drawdown tổng và Daily Loss chính xác
    all_trades.sort(key=lambda x: x[0])

    equity = initial_capital
    peak = initial_capital
    max_dd_pct = 0.0
    daily_pnl: dict[str, float] = {}
    daily_start_eq: dict[str, float] = {}
    monthly_pnl: dict[str, float] = {}
    gross_win = 0.0
    gross_loss = 0.0
    wins = 0

    for exit_ts, _entry_ts, pnl, _tag in all_trades:
        dt = datetime.fromtimestamp(exit_ts, tz=UTC)
        day_str = dt.strftime("%Y-%m-%d")
        month_str = dt.strftime("%Y-%m")
        if day_str not in daily_start_eq:
            daily_start_eq[day_str] = equity
        daily_pnl[day_str] = daily_pnl.get(day_str, 0.0) + pnl
        monthly_pnl[month_str] = monthly_pnl.get(month_str, 0.0) + pnl

        equity += pnl
        if pnl > 0:
            gross_win += pnl
            wins += 1
        elif pnl < 0:
            gross_loss += abs(pnl)

        if equity > peak:
            peak = equity
        dd_pct = ((peak - equity) / peak * 100.0) if peak > 0 else 0.0
        if dd_pct > max_dd_pct:
            max_dd_pct = dd_pct

    worst_daily_loss_pct = 0.0
    for day_str, pnl_sum in daily_pnl.items():
        if pnl_sum < 0:
            loss_pct = abs(pnl_sum) / max(daily_start_eq[day_str], 1.0) * 100.0
            worst_daily_loss_pct = max(worst_daily_loss_pct, loss_pct)

    net_pct = (equity - initial_capital) / initial_capital * 100.0
    pf = (gross_win / gross_loss) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)
    wr = (wins / len(all_trades) * 100.0) if all_trades else 0.0

    months_span = max(((max_ts or 0) - (min_ts or 0)) / (86400.0 * 30.44), 1.0)
    avg_monthly_pct = net_pct / months_span
    pos_months = sum(1 for v in monthly_pnl.values() if v > 0)
    total_months = len(monthly_pnl)

    prop_pass = net_pct >= 8.0 and worst_daily_loss_pct < 5.0 and max_dd_pct < 10.0

    return {
        "split": split_mode.upper(),
        "cost_mult": cost_mult,
        "total_trades": len(all_trades),
        "net_pct": round(net_pct, 2),
        "pf": round(pf, 2),
        "win_rate_pct": round(wr, 1),
        "max_dd_pct": round(max_dd_pct, 2),
        "worst_daily_loss_pct": round(worst_daily_loss_pct, 2),
        "months_span": round(months_span, 1),
        "avg_monthly_pct": round(avg_monthly_pct, 2),
        "positive_months": f"{pos_months}/{total_months}",
        "prop_firm_pass": prop_pass,
        "monthly_pnl": {k: round(v, 2) for k, v in sorted(monthly_pnl.items())},
        "legs": leg_summaries,
    }


def run_multi_asset_oos_report() -> dict[str, Any]:
    """Chạy kiểm chứng toàn diện: Multi-Asset OOS 1x, OOS 2x Stress, và XAUUSD standalone."""
    train_1x = _simulate_combined_portfolio(DEFAULT_PORTFOLIO_LEGS, "train", cost_mult=1.0)
    oos_1x = _simulate_combined_portfolio(DEFAULT_PORTFOLIO_LEGS, "oos", cost_mult=1.0)
    oos_2x = _simulate_combined_portfolio(DEFAULT_PORTFOLIO_LEGS, "oos", cost_mult=2.0)

    # Kiểm chứng thêm danh mục tập trung XAUUSD (3 bot bổ trợ: SessionBO + Donchian + VolBO)
    gold_legs = [
        PortfolioLeg("XAUUSDm", "XAUUSD_1h_yahoo.csv", SessionRangeBreakoutStrategy, 0.4),
        PortfolioLeg("XAUUSDm", "XAUUSD_1h_yahoo.csv", DonchianTrendStrategy, 0.4),
        PortfolioLeg("XAUUSDm", "XAUUSD_1h_yahoo.csv", VolatilityBreakoutStrategy, 0.4),
        PortfolioLeg("XAUUSDm", "XAUUSD_1h_yahoo.csv", LiquiditySweepStrategy, 0.3),
    ]
    gold_oos_1x = _simulate_combined_portfolio(gold_legs, "oos", cost_mult=1.0)
    gold_oos_2x = _simulate_combined_portfolio(gold_legs, "oos", cost_mult=2.0)

    report = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "portfolio_5leg_train_1x": train_1x,
        "portfolio_5leg_oos_1x": oos_1x,
        "portfolio_5leg_oos_2x": oos_2x,
        "gold_4bot_oos_1x": gold_oos_1x,
        "gold_4bot_oos_2x": gold_oos_2x,
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    out_file = REPORTS_DIR / "portfolio_oos_report.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _print_block(title: str, d: dict[str, Any]) -> None:
    print(f"\n=== {title} ===")
    print(
        f"  Trades={d['total_trades']} | Net={d['net_pct']:+.2f}% | PF={d['pf']:.2f} | "
        f"WR={d['win_rate_pct']:.1f}% | MaxDD={d['max_dd_pct']:.2f}% | "
        f"WorstDay={d['worst_daily_loss_pct']:.2f}% | Avg/Mo={d['avg_monthly_pct']:+.2f}% "
        f"({d['positive_months']} pos mos) | PropPass={d['prop_firm_pass']}"
    )
    for leg in d["legs"]:
        print(
            f"    - {leg['symbol']:<8} {leg['bot_id']:<20} (risk {leg['risk_pct']}%) : "
            f"{leg['trades']:>3}t | Net={leg['net_pct']:>+6.2f}% | PF={leg['pf']:.2f} | "
            f"DD={leg['dd_pct']:.2f}%"
        )


if __name__ == "__main__":
    rep = run_multi_asset_oos_report()
    _print_block("5-LEG MULTI-ASSET PORTFOLIO (TRAIN 1x)", rep["portfolio_5leg_train_1x"])
    _print_block("5-LEG MULTI-ASSET PORTFOLIO (OOS 1x — REAL UNSEEN)", rep["portfolio_5leg_oos_1x"])
    _print_block("5-LEG MULTI-ASSET PORTFOLIO (OOS 2x STRESS)", rep["portfolio_5leg_oos_2x"])
    _print_block("GOLD 4-BOT PORTFOLIO (OOS 1x — REAL UNSEEN)", rep["gold_4bot_oos_1x"])
    _print_block("GOLD 4-BOT PORTFOLIO (OOS 2x STRESS)", rep["gold_4bot_oos_2x"])
