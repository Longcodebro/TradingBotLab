"""Đánh giá danh mục CTA Đa tài sản (10Y Daily + H4) trên tập OOS 30% (3 năm ngoài mẫu)."""

import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from bots.cta_trailing_trend import CtaTrailingTrendStrategy
from core.cost_model import CostModel
from core.models import Bar
from datasets.loader import load_bars_from_csv
from datasets.splitter import split_chronological
from evaluation.runner import build_backtest_config, run_single_backtest
from evaluation.walk_forward import RAW_DIR, REPORTS_DIR
from features.mtf import resample_bars_causal


@dataclass(frozen=True)
class CtaLeg:
    symbol: str
    csv_name: str
    timeframe: str  # "1d" | "4h"
    risk_pct: float


# Danh mục CTA 4 tài sản KHÔNG TƯƠNG QUAN (Vàng, BTC, Dầu, Yên) chọn thuần từ Train 70%
CTA_DAILY_LEGS: list[CtaLeg] = [
    CtaLeg("XAUUSDm", "XAUUSD_1d_yahoo.csv", "1d", 0.75),
    CtaLeg("BTCUSDm", "BTCUSD_1d_yahoo.csv", "1d", 0.75),
    CtaLeg("USOILm", "USOIL_1d_yahoo.csv", "1d", 0.75),
    CtaLeg("USDJPYm", "USDJPY_1d_yahoo.csv", "1d", 0.75),
]

# Danh mục CTA Hybrid (Daily 4 tài sản + H4 Vàng/Yên để tăng nhịp lệnh cho quỹ)
CTA_HYBRID_LEGS: list[CtaLeg] = [
    CtaLeg("XAUUSDm", "XAUUSD_1d_yahoo.csv", "1d", 0.60),
    CtaLeg("BTCUSDm", "BTCUSD_1d_yahoo.csv", "1d", 0.60),
    CtaLeg("USOILm", "USOIL_1d_yahoo.csv", "1d", 0.60),
    CtaLeg("USDJPYm", "USDJPY_1d_yahoo.csv", "1d", 0.60),
    CtaLeg("XAUUSDm", "XAUUSD_1h_yahoo.csv", "4h", 0.45),
    CtaLeg("USDJPYm", "USDJPY_1h_yahoo.csv", "4h", 0.45),
]


def _load_leg_bars(leg: CtaLeg) -> list[Bar]:
    bars = load_bars_from_csv(RAW_DIR / leg.csv_name)
    if leg.timeframe == "4h":
        bars_4h, _ = resample_bars_causal(bars, tf_seconds=14400)
        return bars_4h
    return bars


def simulate_cta_portfolio(
    legs: list[CtaLeg],
    split_mode: str = "oos",
    cost_mult: float = 1.0,
    initial_capital: float = 10_000.0,
) -> dict[str, Any]:
    leg_rows: list[dict[str, Any]] = []
    all_trades: list[tuple[int, int, float, str]] = []
    min_ts: int | None = None
    max_ts: int | None = None

    for leg in legs:
        bars = _load_leg_bars(leg)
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
            chunk, CtaTrailingTrendStrategy({}), symbol=leg.symbol, config=cfg
        )
        m = res.metrics
        leg_rows.append(
            {
                "symbol": leg.symbol,
                "timeframe": leg.timeframe,
                "risk_pct": leg.risk_pct,
                "trades": m.total_trades,
                "net_pct": round(m.net_profit_pct, 2),
                "pf": round(m.profit_factor, 2),
                "wr": round(m.win_rate, 1),
                "dd_pct": round(m.max_drawdown_pct, 2),
            }
        )
        for tr in res.trades:
            tag = f"{leg.symbol}_{leg.timeframe}"
            all_trades.append((tr.exit_time, tr.entry_time, tr.pnl_net, tag))

    all_trades.sort(key=lambda x: x[0])

    equity = initial_capital
    peak = initial_capital
    max_dd_pct = 0.0
    daily_pnl: dict[str, float] = {}
    daily_start: dict[str, float] = {}
    yearly_pnl: dict[str, float] = {}
    monthly_pnl: dict[str, float] = {}
    gross_win = 0.0
    gross_loss = 0.0
    wins = 0

    for exit_ts, _entry_ts, pnl, _tag in all_trades:
        dt = datetime.fromtimestamp(exit_ts, tz=UTC)
        d_key = dt.strftime("%Y-%m-%d")
        m_key = dt.strftime("%Y-%m")
        y_key = dt.strftime("%Y")
        if d_key not in daily_start:
            daily_start[d_key] = equity
        daily_pnl[d_key] = daily_pnl.get(d_key, 0.0) + pnl
        monthly_pnl[m_key] = monthly_pnl.get(m_key, 0.0) + pnl
        yearly_pnl[y_key] = yearly_pnl.get(y_key, 0.0) + pnl

        equity += pnl
        if pnl > 0:
            gross_win += pnl
            wins += 1
        elif pnl < 0:
            gross_loss += abs(pnl)
        if equity > peak:
            peak = equity
        dd_pct = ((peak - equity) / peak * 100.0) if peak > 0 else 0.0
        max_dd_pct = max(max_dd_pct, dd_pct)

    worst_daily_pct = 0.0
    for d_key, pnl_sum in daily_pnl.items():
        if pnl_sum < 0:
            worst_daily_pct = max(
                worst_daily_pct, abs(pnl_sum) / max(daily_start[d_key], 1.0) * 100.0
            )

    net_pct = (equity - initial_capital) / initial_capital * 100.0
    pf = (gross_win / gross_loss) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)
    wr = (wins / len(all_trades) * 100.0) if all_trades else 0.0
    months_span = max(((max_ts or 0) - (min_ts or 0)) / (86400.0 * 30.44), 1.0)
    avg_monthly_pct = net_pct / months_span
    pos_mos = sum(1 for v in monthly_pnl.values() if v > 0)
    prop_pass = net_pct >= 8.0 and worst_daily_pct < 5.0 and max_dd_pct < 10.0

    return {
        "split": split_mode.upper(),
        "cost_mult": cost_mult,
        "total_trades": len(all_trades),
        "net_pct": round(net_pct, 2),
        "pf": round(pf, 2),
        "win_rate_pct": round(wr, 1),
        "max_dd_pct": round(max_dd_pct, 2),
        "worst_daily_loss_pct": round(worst_daily_pct, 2),
        "months_span": round(months_span, 1),
        "avg_monthly_pct": round(avg_monthly_pct, 2),
        "positive_months": f"{pos_mos}/{len(monthly_pnl)}",
        "prop_firm_pass": prop_pass,
        "yearly_pnl_usd": {k: round(v, 2) for k, v in sorted(yearly_pnl.items())},
        "legs": leg_rows,
    }


def run_cta_oos_suite() -> dict[str, Any]:
    report = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "cta_daily_train_1x": simulate_cta_portfolio(CTA_DAILY_LEGS, "train", 1.0),
        "cta_daily_oos_1x": simulate_cta_portfolio(CTA_DAILY_LEGS, "oos", 1.0),
        "cta_daily_oos_2x": simulate_cta_portfolio(CTA_DAILY_LEGS, "oos", 2.0),
        "cta_hybrid_oos_1x": simulate_cta_portfolio(CTA_HYBRID_LEGS, "oos", 1.0),
        "cta_hybrid_oos_2x": simulate_cta_portfolio(CTA_HYBRID_LEGS, "oos", 2.0),
    }
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "cta_oos_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    return report


def _print_summary(title: str, d: dict[str, Any]) -> None:
    print(f"\n=== {title} ===")
    print(
        f"  Trades={d['total_trades']} | Net={d['net_pct']:+.2f}% | PF={d['pf']:.2f} | "
        f"WR={d['win_rate_pct']:.1f}% | MaxDD={d['max_dd_pct']:.2f}% | "
        f"WorstDay={d['worst_daily_loss_pct']:.2f}% | Avg/Mo={d['avg_monthly_pct']:+.2f}% "
        f"({d['positive_months']} pos mos) | PropPass={d['prop_firm_pass']}"
    )
    print(f"  Yearly PnL ($10k): {d['yearly_pnl_usd']}")
    for leg in d["legs"]:
        print(
            f"    - {leg['symbol']:<8} {leg['timeframe']:<3} (risk {leg['risk_pct']}%) : "
            f"{leg['trades']:>3}t | Net={leg['net_pct']:>+6.2f}% | PF={leg['pf']:.2f} | "
            f"WR={leg['wr']:>5.1f}% | DD={leg['dd_pct']:.2f}%"
        )


if __name__ == "__main__":
    rep = run_cta_oos_suite()
    _print_summary("CTA 4-ASSET DAILY (TRAIN 7Y: 2016-2023 | 1x)", rep["cta_daily_train_1x"])
    _print_summary("CTA 4-ASSET DAILY (OOS 3Y: 2024-2026 | 1x UNSEEN)", rep["cta_daily_oos_1x"])
    _print_summary("CTA 4-ASSET DAILY (OOS 3Y: 2024-2026 | 2x STRESS)", rep["cta_daily_oos_2x"])
    _print_summary("CTA HYBRID DAILY+H4 (OOS UNSEEN | 1x)", rep["cta_hybrid_oos_1x"])
    _print_summary("CTA HYBRID DAILY+H4 (OOS UNSEEN | 2x STRESS)", rep["cta_hybrid_oos_2x"])
