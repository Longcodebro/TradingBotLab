"""A/B Test: Baseline 2-Pillar vs Causal ML Meta-Labeling (Expanding Logistic Regression)."""

import json
import math
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from core.cost_model import CostModel
from core.indicators import compute_atr, compute_rsi
from core.models import Bar
from datasets.loader import load_bars_from_csv
from evaluation.prop_challenge_sim import SURVIVAL_PORTFOLIO_LEGS
from evaluation.runner import build_backtest_config, run_single_backtest
from evaluation.walk_forward import RAW_DIR, REPORTS_DIR
from features.mean_reversion import compute_rolling_hurst
from features.trend_strength import compute_adx, compute_efficiency_ratio
from features.volatility import compute_atr_percentile


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def _fit_logreg_l2(
    xs: list[list[float]],
    ys: list[int],
    l2: float = 1.0,
    lr: float = 0.08,
    epochs: int = 250,
) -> tuple[list[float], float, list[float], list[float]]:
    """Logistic Regression thuần Python có chuẩn hóa z-score + L2 (chống overfit mẫu ít)."""
    d = len(xs[0])
    n = len(xs)
    means = [sum(row[j] for row in xs) / n for j in range(d)]
    stds = [
        max(math.sqrt(sum((row[j] - means[j]) ** 2 for row in xs) / n), 1e-6)
        for j in range(d)
    ]
    zxs = [[(row[j] - means[j]) / stds[j] for j in range(d)] for row in xs]

    w = [0.0] * d
    b = 0.0
    for _ in range(epochs):
        gw = [l2 * w[j] / n for j in range(d)]
        gb = 0.0
        for row, y in zip(zxs, ys, strict=True):
            p = _sigmoid(sum(w[j] * row[j] for j in range(d)) + b)
            err = p - y
            gb += err / n
            for j in range(d):
                gw[j] += (err * row[j]) / n
        b -= lr * gb
        for j in range(d):
            w[j] -= lr * gw[j]
    return w, b, means, stds


def _predict_proba(
    x: list[float], w: list[float], b: float, means: list[float], stds: list[float]
) -> float:
    z = sum(w[j] * ((x[j] - means[j]) / stds[j]) for j in range(len(w))) + b
    return _sigmoid(z)


def _compute_causal_features(bars: list[Bar]) -> dict[int, list[float]]:
    """Tạo vector 5 đặc trưng causal tại mỗi nến (map theo bar.time để tra cứu tại entry)."""
    adx = compute_adx(bars, 14)
    er = compute_efficiency_ratio(bars, 14)
    atr_pct = compute_atr_percentile(bars, 14, 100)
    hurst = compute_rolling_hurst(bars, 100)
    rsi = compute_rsi(bars, 14)
    atr = compute_atr(bars, 14)
    out: dict[int, list[float]] = {}
    for i in range(1, len(bars)):
        # Chốt chặn zero look-ahead: entry Open nến i chỉ đọc đặc trưng đã đóng của nến i - 1
        vals = (adx[i - 1], er[i - 1], atr_pct[i - 1], hurst[i - 1], rsi[i - 1], atr[i - 1])
        if any(math.isnan(v) for v in vals):
            continue
        out[bars[i].time] = [
            adx[i - 1] / 50.0,
            er[i - 1],
            atr_pct[i - 1] / 100.0,
            hurst[i - 1],
            (rsi[i - 1] - 50.0) / 50.0,
        ]
    return out


def _eval_curve(trades: list[tuple[int, float]], cap: float = 10_000.0) -> dict[str, Any]:
    trades_sorted = sorted(trades, key=lambda x: x[0])
    eq = cap
    pk = cap
    mdd = 0.0
    gw = 0.0
    gl = 0.0
    wins = 0
    for _ts, pnl in trades_sorted:
        eq += pnl
        pk = max(pk, eq)
        mdd = max(mdd, (pk - eq) / pk * 100.0)
        if pnl > 0:
            gw += pnl
            wins += 1
        elif pnl < 0:
            gl += abs(pnl)
    net_pct = (eq - cap) / cap * 100.0
    pf = (gw / gl) if gl > 0 else (99.0 if gw > 0 else 0.0)
    wr = (wins / len(trades_sorted) * 100.0) if trades_sorted else 0.0
    return {
        "trades": len(trades_sorted),
        "net_pct": round(net_pct, 2),
        "pf": round(pf, 2),
        "wr_pct": round(wr, 1),
        "max_dd_pct": round(mdd, 2),
        "return_to_dd": round(net_pct / max(mdd, 0.1), 2),
    }


def run_meta_label_ab_test(cost_mult: float = 1.0, prob_threshold: float = 0.40) -> dict[str, Any]:
    """Expanding Walk-Forward: tại mỗi lệnh mới, ML CHỈ học từ các lệnh ĐÃ ĐÓNG trước đó."""
    all_records: list[dict[str, Any]] = []
    bars_cache: dict[str, list[Bar]] = {}
    feat_cache: dict[str, dict[int, list[float]]] = {}

    for leg in SURVIVAL_PORTFOLIO_LEGS:
        if leg.symbol not in bars_cache:
            b_list = load_bars_from_csv(RAW_DIR / leg.csv_name)
            bars_cache[leg.symbol] = b_list
            feat_cache[leg.symbol] = _compute_causal_features(b_list)
        b_list = bars_cache[leg.symbol]
        f_map = feat_cache[leg.symbol]

        base_cfg = build_backtest_config(leg.symbol)
        cm = base_cfg.cost_model
        cfg = replace(
            base_cfg,
            initial_capital=10_000.0,
            sizing_value=leg.risk_pct,
            cost_model=CostModel(
                commission_rate=cm.commission_rate * cost_mult,
                slippage_bps=cm.slippage_bps * cost_mult,
                spread=cm.spread * cost_mult,
            ),
        )
        res = run_single_backtest(
            b_list, leg.bot_cls(dict(leg.params)), symbol=leg.symbol, config=cfg
        )
        for tr in res.trades:
            if tr.exit_reason == "end_of_data":
                continue
            fv = f_map.get(tr.entry_time)
            if fv is None:
                continue
            is_cta = 1.0 if "CTA" in leg.label else 0.0
            side_num = 1.0 if tr.side == "long" else -1.0
            all_records.append(
                {
                    "entry_time": tr.entry_time,
                    "exit_time": tr.exit_time,
                    "pnl": tr.pnl_net,
                    "y": 1 if tr.pnl_net > 0 else 0,
                    "x": [*fv, is_cta, side_num],
                }
            )

    all_records.sort(key=lambda r: r["entry_time"])
    # Giai đoạn warmup để ML có >= 150 lệnh đã đóng trước khi bắt đầu so sánh A/B công bằng
    eval_start_ts = all_records[150]["entry_time"] if len(all_records) > 200 else 0

    base_trades: list[tuple[int, float]] = []
    ml_filter_trades: list[tuple[int, float]] = []
    ml_scale_trades: list[tuple[int, float]] = []

    last_train_n = 0
    model: tuple[list[float], float, list[float], list[float]] | None = None

    for rec in all_records:
        if rec["entry_time"] < eval_start_ts:
            continue
        base_trades.append((rec["exit_time"], rec["pnl"]))

        # Chỉ học từ những lệnh có exit_time < entry_time hiện tại (0% look-ahead)
        past = [r for r in all_records if r["exit_time"] < rec["entry_time"]]
        if len(past) >= 120 and (model is None or len(past) - last_train_n >= 20):
            xs = [r["x"] for r in past]
            ys = [r["y"] for r in past]
            model = _fit_logreg_l2(xs, ys, l2=2.0, lr=0.08, epochs=250)
            last_train_n = len(past)

        if model is None:
            ml_filter_trades.append((rec["exit_time"], rec["pnl"]))
            ml_scale_trades.append((rec["exit_time"], rec["pnl"]))
            continue

        w, b, means, stds = model
        p_win = _predict_proba(rec["x"], w, b, means, stds)

        if p_win >= prob_threshold:
            ml_filter_trades.append((rec["exit_time"], rec["pnl"]))
        # Scale mềm: lệnh xác suất cao giữ 1.0x, trung bình 0.7x, thấp 0.4x
        scale = 1.0 if p_win >= 0.48 else (0.7 if p_win >= 0.36 else 0.4)
        ml_scale_trades.append((rec["exit_time"], rec["pnl"] * scale))

    report = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "eval_trades_period_start": datetime.fromtimestamp(eval_start_ts, tz=UTC).strftime(
            "%Y-%m-%d"
        ),
        "prob_threshold": prob_threshold,
        "baseline_no_ml": _eval_curve(base_trades),
        "ml_hard_filter": _eval_curve(ml_filter_trades),
        "ml_soft_sizing": _eval_curve(ml_scale_trades),
    }
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "meta_label_ab_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    rep = run_meta_label_ab_test()
    print(f"=== CAUSAL ML META-LABELING A/B (OOS from {rep['eval_trades_period_start']}) ===")
    for k in ("baseline_no_ml", "ml_hard_filter", "ml_soft_sizing"):
        d = rep[k]
        print(
            f"  {k:<16} | {d['trades']:>3}t | Net={d['net_pct']:>+7.2f}% | "
            f"PF={d['pf']:>4.2f} | WR={d['wr_pct']:>5.1f}% | DD={d['max_dd_pct']:>5.2f}% | "
            f"Ret/DD={d['return_to_dd']:>5.2f}"
        )
