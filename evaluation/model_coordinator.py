"""Model Điều Phối Trung Tâm (Causal Meta-Labeling + Dynamic Risk Sizing + Prop/Real-Money Eval)."""

import json
import math
import random
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.backtester import compute_prop_risk_mult, run_backtest
from core.cost_model import CostConfig, get_cost_config
from core.indicators import compute_atr, compute_donchian, compute_ema, compute_rsi
from core.models import Bar
from datasets.loader import load_bars_csv, split_recent_holdout
from evaluation.prop_eval import RAW_DIR, REPORT_PATH
from strategies.donchian_dynamic import DonchianDynamicStrategy
from strategies.squeeze_breakout_dynamic import SqueezeBreakoutDynamicStrategy
from strategies.trend_pullback_dynamic import TrendPullbackDynamicStrategy

COORDINATOR_REPORT_PATH = Path(__file__).resolve().parent / "coordinator_report.json"


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def fit_logreg_l2(
    xs: list[list[float]],
    ys: list[int],
    l2: float = 2.0,
    lr: float = 0.08,
    epochs: int = 250,
) -> tuple[list[float], float, list[float], list[float]]:
    """Logistic Regression thuần Python có z-score + L2 (chống overfit mẫu ít)."""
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


def predict_proba(
    x: list[float],
    model: tuple[list[float], float, list[float], list[float]],
) -> float:
    w, b, means, stds = model
    z = sum(w[j] * ((x[j] - means[j]) / stds[j]) for j in range(len(w))) + b
    return _sigmoid(z)


def compute_causal_feature_map(bars: list[Bar]) -> dict[int, list[float]]:
    """Tính vector 5 đặc trưng chuỗi dừng từ nến i-1 để gán cho lệnh mở tại Open nến i."""
    closes = [b.close for b in bars]
    ema20 = compute_ema(closes, 20)
    ema50 = compute_ema(closes, 50)
    atr = compute_atr(bars, 14)
    rsi = compute_rsi(closes, 14)
    hi20, lo20 = compute_donchian(bars, 20)

    atr_pct_series = [
        (atr[i] / closes[i] * 100.0) if not math.isnan(atr[i]) and closes[i] > 0 else math.nan
        for i in range(len(bars))
    ]

    out: dict[int, list[float]] = {}
    for i in range(105, len(bars)):
        p = i - 1  # Khóa cứng đọc nến i-1 đã đóng
        vals = (ema20[p], ema50[p], atr[p], rsi[p], hi20[p], lo20[p], atr_pct_series[p])
        if any(math.isnan(v) for v in vals) or atr[p] <= 0:
            continue
        win = [v for v in atr_pct_series[max(0, p - 99) : p + 1] if not math.isnan(v)]
        atr_rank = sum(1 for v in win if v <= atr_pct_series[p]) / max(len(win), 1)
        rng20 = max(hi20[p] - lo20[p], 1e-9)
        don_pos = (closes[p] - lo20[p]) / rng20
        out[bars[i].time] = [
            (closes[p] - ema20[p]) / atr[p],
            (closes[p] - ema50[p]) / atr[p],
            atr_rank,
            (rsi[p] - 50.0) / 50.0,
            don_pos,
        ]
    return out


def _build_strat(name: str):
    if name == "Donchian_20":
        return DonchianDynamicStrategy(entry_period=20)
    if name == "Donchian_55":
        return DonchianDynamicStrategy(entry_period=55)
    if name == "TrendPullback":
        return TrendPullbackDynamicStrategy()
    if name == "SqueezeBreakout_24":
        return SqueezeBreakoutDynamicStrategy(lookback=24)
    raise ValueError(f"Unknown strategy: {name}")


def _simulate_portfolio_curve(
    events: list[dict[str, Any]],
    initial_capital: float = 10_000.0,
) -> dict[str, Any]:
    """Mô phỏng danh mục chuẩn Prop Firm (RiskGuard causal tại thời điểm ENTRY)."""
    if not events:
        return {
            "trades": 0,
            "net_pct": 0.0,
            "pf": 0.0,
            "wr_pct": 0.0,
            "exp_r": 0.0,
            "max_dd_pct": 0.0,
            "worst_day_pct": 0.0,
            "trades_r": [],
        }

    # Tạo timeline ENTRY (0) và EXIT (1) để khóa risk_mult tại đúng thời điểm mở lệnh
    timeline: list[tuple[int, int, int]] = []
    for idx, ev in enumerate(events):
        timeline.append((ev["entry_time"], 0, idx))
        timeline.append((ev["exit_time"], 1, idx))
    timeline.sort(key=lambda x: (x[0], x[1]))

    eq = initial_capital
    pk = initial_capital
    max_dd = 0.0
    cur_day = None
    day_start_eq = initial_capital
    daily_pnl: dict[object, float] = {}
    locked_mult: dict[int, float] = {}
    realized_r: list[float] = []
    gw = 0.0
    gl = 0.0
    wins = 0

    for ts, etype, idx in timeline:
        day = datetime.fromtimestamp(ts, tz=UTC).date()
        if day != cur_day:
            cur_day = day
            day_start_eq = eq
        if etype == 0:
            locked_mult[idx] = compute_prop_risk_mult(eq, pk, day_start_eq) * events[idx]["scale"]
        else:
            rmult = locked_mult.get(idx, 1.0)
            if rmult <= 0:
                continue
            pnl = events[idx]["pnl_net"] * rmult
            r_val = events[idx]["r_multiple"] * rmult
            pct = (pnl / eq) * 100.0
            eq += pnl
            pk = max(pk, eq)
            max_dd = max(max_dd, (pk - eq) / pk * 100.0)
            daily_pnl[day] = daily_pnl.get(day, 0.0) + pct
            realized_r.append(r_val)
            if pnl > 0:
                gw += pnl
                wins += 1
            elif pnl < 0:
                gl += abs(pnl)

    n = len(realized_r)
    pf = (gw / gl) if gl > 0 else (99.0 if gw > 0 else 0.0)
    return {
        "trades": n,
        "net_pct": round((eq - initial_capital) / initial_capital * 100.0, 2),
        "pf": round(pf, 2),
        "wr_pct": round((wins / n * 100.0) if n else 0.0, 1),
        "exp_r": round((sum(realized_r) / n) if n else 0.0, 3),
        "max_dd_pct": round(max_dd, 2),
        "worst_day_pct": round(min(daily_pnl.values(), default=0.0), 2),
        "trades_r": realized_r,
    }


def _prop_mc_pass(
    trades_r: list[float], risk_pct: float = 0.35, n_sims: int = 2000
) -> dict[str, float]:
    if len(trades_r) < 10:
        return {"pass_rate_pct": 0.0, "fail_dd_pct": 0.0}
    rng = random.Random(42)
    passed = 0
    failed = 0
    for _ in range(n_sims):
        eq = 100.0
        pk = 100.0
        for _t in range(150):
            r = rng.choice(trades_r)
            eq += eq * (risk_pct / 100.0) * r
            pk = max(pk, eq)
            if (pk - eq) / pk * 100.0 >= 10.0 or eq <= 90.0:
                failed += 1
                break
            if eq >= 108.0:
                passed += 1
                break
    return {
        "pass_rate_pct": round(passed / n_sims * 100.0, 1),
        "fail_dd_pct": round(failed / n_sims * 100.0, 1),
    }


def run_coordinator_ab_evaluation(
    cost_mult: float = 1.0,
    prob_threshold: float = 0.42,
) -> dict[str, Any]:
    """Đánh giá A/B toàn hệ thống: Baseline vs Model Điều Phối (Expanding Causal ML)."""
    if not REPORT_PATH.exists():
        raise RuntimeError("Missing pass_report.json; run evaluation.prop_eval first.")
    rep = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    legs = rep.get("passed_legs", [])

    all_records: list[dict[str, Any]] = []
    bars_cache: dict[str, list[Bar]] = {}
    feat_cache: dict[str, dict[int, list[float]]] = {}
    oos_start_ts: int | None = None

    for leg in legs:
        csv_name = leg["csv_name"]
        symbol = leg["symbol"]
        tf = leg["timeframe"]
        if csv_name not in bars_cache:
            b_list = load_bars_csv(RAW_DIR / csv_name)
            bars_cache[csv_name] = b_list
            feat_cache[csv_name] = compute_causal_feature_map(b_list)
        b_list = bars_cache[csv_name]
        f_map = feat_cache[csv_name]

        # Mốc OOS chung (Valid 540d + Test 30d = 570 ngày gần nhất)
        split = split_recent_holdout(b_list, valid_days=540, test_days=30, purge_bars=5)
        if split.valid:
            cur_oos = split.valid[0].time
            oos_start_ts = cur_oos if oos_start_ts is None else min(oos_start_ts, cur_oos)

        base_c = get_cost_config(symbol)
        costs = CostConfig(
            spread=base_c.spread * cost_mult,
            commission_rate=base_c.commission_rate * cost_mult,
            slippage_bps=base_c.slippage_bps * cost_mult,
        )
        res = run_backtest(
            b_list, _build_strat(leg["strategy"]), symbol=symbol, base_risk_pct=0.35, cost_cfg=costs
        )
        is_1d = 1.0 if tf == "1d" else 0.0
        for tr in res.trades:
            fv = f_map.get(tr.entry_time)
            if fv is None:
                continue
            all_records.append(
                {
                    "entry_time": tr.entry_time,
                    "exit_time": tr.exit_time,
                    "pnl_net": tr.pnl_net,
                    "r_multiple": tr.r_multiple,
                    "y": 1 if tr.pnl_net > 0 else 0,
                    "x": [*fv, float(tr.side), is_1d],
                    "scale": 1.0,
                }
            )

    all_records.sort(key=lambda r: r["entry_time"])
    cutoff = oos_start_ts or 0

    baseline_oos: list[dict[str, Any]] = []
    coord_oos: list[dict[str, Any]] = []
    model = None
    last_fit_count = 0

    for rec in all_records:
        # Chỉ học từ các lệnh ĐÃ ĐÓNG hoàn toàn trước entry_time của lệnh hiện tại
        ready_train = [r for r in all_records if r["exit_time"] < rec["entry_time"]]
        if len(ready_train) >= 25 and (model is None or len(ready_train) - last_fit_count >= 10):
            xs = [r["x"] for r in ready_train]
            ys = [r["y"] for r in ready_train]
            model = fit_logreg_l2(xs, ys, l2=2.0)
            last_fit_count = len(ready_train)

        if rec["entry_time"] < cutoff:
            continue

        baseline_oos.append(dict(rec))
        if model is None:
            coord_oos.append(dict(rec))
        else:
            prob = predict_proba(rec["x"], model)
            if prob >= prob_threshold:
                # Scale size mượt theo xác suất model (0.7x -> 1.25x)
                scale = round(min(1.25, max(0.70, 0.70 + (prob - prob_threshold) * 1.8)), 2)
                c_rec = dict(rec)
                c_rec["scale"] = scale
                coord_oos.append(c_rec)

    base_res = _simulate_portfolio_curve(baseline_oos)
    coord_res = _simulate_portfolio_curve(coord_oos)
    base_mc = _prop_mc_pass(base_res.pop("trades_r"))
    coord_mc = _prop_mc_pass(coord_res.pop("trades_r"))

    oos_dt_str = datetime.fromtimestamp(cutoff, tz=UTC).strftime("%Y-%m-%d") if cutoff else ""
    return {
        "cost_multiplier": cost_mult,
        "prob_threshold": prob_threshold,
        "oos_from_utc": oos_dt_str,
        "baseline_portfolio": {**base_res, **base_mc},
        "model_coordinated_portfolio": {**coord_res, **coord_mc},
    }


if __name__ == "__main__":
    rep_1x = run_coordinator_ab_evaluation(cost_mult=1.0, prob_threshold=0.42)
    rep_2x = run_coordinator_ab_evaluation(cost_mult=2.0, prob_threshold=0.42)
    full = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "stress_1x": rep_1x,
        "stress_2x": rep_2x,
    }
    COORDINATOR_REPORT_PATH.write_text(json.dumps(full, indent=2), encoding="utf-8")
    for label, r in [("1x Phí Exness", rep_1x), ("2x Phí Stress", rep_2x)]:
        b = r["baseline_portfolio"]
        m = r["model_coordinated_portfolio"]
        print(f"=== {label} (OOS từ {r['oos_from_utc']}) ===")
        print(
            f"  Baseline (No Model) | {b['trades']:>3}t | Net={b['net_pct']:>+6.2f}% | "
            f"PF={b['pf']:<4} | WR={b['wr_pct']}% | DD=-{b['max_dd_pct']}% | "
            f"PropMC={b['pass_rate_pct']}%"
        )
        print(
            f"  Model Coordinator   | {m['trades']:>3}t | Net={m['net_pct']:>+6.2f}% | "
            f"PF={m['pf']:<4} | WR={m['wr_pct']}% | DD=-{m['max_dd_pct']}% | "
            f"PropMC={m['pass_rate_pct']}%"
        )
