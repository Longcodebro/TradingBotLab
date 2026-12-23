"""Đánh giá đa tài sản (EURUSD, XAUUSD, BTC, ETH) trên Train -> MCPT -> Valid -> Test 30d."""

import json
import random
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.backtester import run_backtest
from datasets.loader import load_bars_csv, split_recent_holdout
from evaluation.mcpt import compute_mcpt_pvalue
from strategies.donchian_dynamic import DonchianDynamicStrategy
from strategies.squeeze_breakout_dynamic import SqueezeBreakoutDynamicStrategy
from strategies.trend_pullback_dynamic import TrendPullbackDynamicStrategy

RAW_DIR = Path(__file__).resolve().parent.parent / "datasets" / "raw"
REPORT_PATH = Path(__file__).resolve().parent / "pass_report.json"

CANDIDATE_ASSETS: list[tuple[str, str, str]] = [
    ("EURUSDm", "1h", "EURUSDm_1h_exness.csv"),
    ("XAUUSDm", "1h", "XAUUSD_1h_yahoo.csv"),
    ("BTCUSDm", "1h", "BTCUSD_1h_yahoo.csv"),
    ("ETHUSDm", "1h", "ETHUSD_1h_yahoo.csv"),
    ("EURUSDm", "1d", "EURUSDm_1d_exness.csv"),
    ("XAUUSDm", "1d", "XAUUSD_1d_yahoo.csv"),
    ("BTCUSDm", "1d", "BTCUSD_1d_yahoo.csv"),
    ("ETHUSDm", "1d", "ETHUSD_1d_yahoo.csv"),
]

STRATEGY_FACTORIES = {
    "Donchian_20": lambda: DonchianDynamicStrategy(entry_period=20),
    "Donchian_55": lambda: DonchianDynamicStrategy(entry_period=55),
    "TrendPullback": lambda: TrendPullbackDynamicStrategy(),
    "SqueezeBreakout_24": lambda: SqueezeBreakoutDynamicStrategy(lookback=24),
}


def prop_mc_pass_rate(trades_r: list[float], risk_pct: float = 0.35, n_sims: int = 1500) -> float:
    if len(trades_r) < 10:
        return 0.0
    rng = random.Random(42)
    passed = 0
    for _ in range(n_sims):
        eq = 100.0
        pk = 100.0
        for _t in range(150):
            r = rng.choice(trades_r)
            eq += eq * (risk_pct / 100.0) * r
            pk = max(pk, eq)
            if (pk - eq) / pk * 100.0 >= 10.0 or eq <= 90.0:
                break
            if eq >= 108.0:
                passed += 1
                break
    return round(passed / n_sims * 100.0, 1)


def run_multi_asset_evaluation(n_perms: int = 20) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    passed_legs: list[dict[str, Any]] = []

    for symbol, tf, csv_name in CANDIDATE_ASSETS:
        csv_path = RAW_DIR / csv_name
        if not csv_path.exists():
            continue
        bars = load_bars_csv(csv_path)
        valid_days = 180 if tf == "1h" else 540
        purge_bars = 24 if tf == "1h" else 5
        split = split_recent_holdout(
            bars, valid_days=valid_days, test_days=30, purge_bars=purge_bars
        )

        # Thêm warmup 205 nến từ ngay trước Valid/Test để chỉ báo EMA200 không bị NaN,
        # nhưng chỉ tính lệnh trong phạm vi Valid/Test thực tế bằng cách chạy trên chuỗi nối tiếp?
        # Để tuyệt đối sạch, giữ nguyên split.valid & split.test; nếu < 250 nến (1d 30d),
        # chỉ đánh giá 30d trên khung 1h (có ~500-720 nến) hoặc dùng warmup chỉ đọc quá khứ.
        if len(split.train) < 260 or len(split.valid) < 260:
            continue

        for strat_key, factory in STRATEGY_FACTORIES.items():
            res_train = run_backtest(split.train, factory(), symbol=symbol)
            if res_train.trades and len(res_train.trades) < 10:
                continue

            pval = compute_mcpt_pvalue(
                split.train, factory, symbol, res_train.profit_factor, n_perms=n_perms
            )
            res_valid = run_backtest(split.valid, factory(), symbol=symbol)

            # Test 30 ngày gần nhất: nối 210 nến cuối của Valid làm warmup chỉ báo,
            # nhưng chỉ giữ các lệnh có entry_time >= test_start_ts
            test_start_ts = split.test[0].time if split.test else 0
            warmup = split.valid[-210:] if len(split.valid) >= 210 else split.valid
            res_test_full = run_backtest(warmup + split.test, factory(), symbol=symbol)
            test_trades = [t for t in res_test_full.trades if t.entry_time >= test_start_ts]
            test_gw = sum(t.pnl_net for t in test_trades if t.pnl_net > 0)
            test_gl = abs(sum(t.pnl_net for t in test_trades if t.pnl_net < 0))
            raw_pf = (test_gw / test_gl) if test_gl > 0 else (99.0 if test_gw > 0 else 0.0)
            test_pf = round(raw_pf, 2)
            test_net_pct = round(sum(t.pnl_net for t in test_trades) / 10_000.0 * 100.0, 2)

            mc_pass = prop_mc_pass_rate([t.r_multiple for t in res_valid.trades])

            is_pass = (
                len(res_train.trades) >= 15
                and res_train.profit_factor >= 1.15
                and pval <= 0.15
                and res_valid.profit_factor >= 1.05
                and res_valid.max_drawdown_pct < 8.0
                and test_net_pct >= 0.0
            )

            entry = {
                "symbol": symbol,
                "timeframe": tf,
                "csv_name": csv_name,
                "strategy": strat_key,
                "train_trades": len(res_train.trades),
                "train_pf": res_train.profit_factor,
                "train_net_pct": res_train.net_profit_pct,
                "mcpt_p_value": pval,
                "valid_trades": len(res_valid.trades),
                "valid_pf": res_valid.profit_factor,
                "valid_net_pct": res_valid.net_profit_pct,
                "valid_dd_pct": res_valid.max_drawdown_pct,
                "valid_mc_pass_pct": mc_pass,
                "test_30d_trades": len(test_trades),
                "test_30d_net_pct": test_net_pct,
                "test_30d_pf": test_pf,
                "verdict": "PASS" if is_pass else "FAIL",
            }
            rows.append(entry)
            if is_pass:
                passed_legs.append(entry)

    report = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "total_evaluated": len(rows),
        "passed_count": len(passed_legs),
        "passed_legs": passed_legs,
        "all_results": rows,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = run_multi_asset_evaluation(n_perms=20)
    print(f"=== DA TAI SAN EVALUATION: {rep['passed_count']}/{rep['total_evaluated']} PASS ===")
    for r in rep["all_results"]:
        print(
            f"[{r['verdict']:<4}] {r['symbol']:<7} {r['timeframe']:<3} {r['strategy']:<19} | "
            f"Train({r['train_trades']}t PF={r['train_pf']} p={r['mcpt_p_value']}) | "
            f"Valid({r['valid_trades']}t PF={r['valid_pf']} Net={r['valid_net_pct']:+.2f}% "
            f"DD=-{r['valid_dd_pct']}% MC={r['valid_mc_pass_pct']}%) | "
            f"Test30d({r['test_30d_trades']}t Net={r['test_30d_net_pct']:+.2f}%)"
        )
