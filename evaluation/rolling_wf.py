"""Kiểm chứng Purged Rolling Walk-Forward (6 cửa sổ trượt độc lập 2019–2026)."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from core.cost_model import CostModel
from datasets.loader import load_bars_from_csv
from evaluation.prop_challenge_sim import SURVIVAL_PORTFOLIO_LEGS
from evaluation.runner import build_backtest_config, run_single_backtest
from evaluation.walk_forward import RAW_DIR, REPORTS_DIR


def run_6fold_rolling_oos(
    n_folds: int = 6,
    purge_bars: int = 20,
    initial_capital: float = 10_000.0,
    cost_mult: float = 1.0,
) -> dict[str, Any]:
    """Chia 10 năm dữ liệu thành 6 cửa sổ OOS nối tiếp nhau (mỗi cửa sổ ~1.2 năm ngoài mẫu)."""
    bars_by_sym = {
        leg.symbol: load_bars_from_csv(RAW_DIR / leg.csv_name) for leg in SURVIVAL_PORTFOLIO_LEGS
    }
    # Xác định dải thời gian chung có đủ warmup (>= 220 ngày đầu cho SMA 200)
    min_start = max(b[220].time for b in bars_by_sym.values() if len(b) > 250)
    max_end = min(b[-1].time for b in bars_by_sym.values() if b)
    span = max_end - min_start
    fold_sec = span // n_folds

    folds_out: list[dict[str, Any]] = []
    positive_folds = 0

    for f_idx in range(n_folds):
        w_start = min_start + f_idx * fold_sec
        w_end = max_end if f_idx == n_folds - 1 else (min_start + (f_idx + 1) * fold_sec)
        warmup_sec = 230 * 86400 + purge_bars * 86400

        fold_trades: list[tuple[int, float]] = []
        for leg in SURVIVAL_PORTFOLIO_LEGS:
            full_bars = bars_by_sym[leg.symbol]
            # Kèm đoạn warmup phía trước cho SMA(200), nhưng chỉ tính lệnh trong [w_start, w_end)
            sub_bars = [b for b in full_bars if (w_start - warmup_sec) <= b.time <= w_end]
            if len(sub_bars) < 220:
                continue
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
                sub_bars, leg.bot_cls(dict(leg.params)), symbol=leg.symbol, config=cfg
            )
            for tr in res.trades:
                if tr.exit_reason == "end_of_data":
                    continue
                if w_start <= tr.entry_time < w_end:
                    fold_trades.append((tr.exit_time, tr.pnl_net))

        fold_trades.sort(key=lambda x: x[0])
        eq = initial_capital
        pk = initial_capital
        mdd = 0.0
        g_win = 0.0
        g_loss = 0.0
        for _ts, pnl in fold_trades:
            eq += pnl
            pk = max(pk, eq)
            mdd = max(mdd, (pk - eq) / pk * 100.0)
            if pnl > 0:
                g_win += pnl
            elif pnl < 0:
                g_loss += abs(pnl)

        net_pct = (eq - initial_capital) / initial_capital * 100.0
        pf = (g_win / g_loss) if g_loss > 0 else (99.0 if g_win > 0 else 0.0)
        if net_pct > 0:
            positive_folds += 1

        s_str = datetime.fromtimestamp(w_start, tz=UTC).strftime("%Y-%m")
        e_str = datetime.fromtimestamp(w_end, tz=UTC).strftime("%Y-%m")
        folds_out.append(
            {
                "fold": f_idx + 1,
                "period": f"{s_str} -> {e_str}",
                "trades": len(fold_trades),
                "net_pct": round(net_pct, 2),
                "pf": round(pf, 2),
                "max_dd_pct": round(mdd, 2),
            }
        )

    summary = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "n_folds": n_folds,
        "cost_mult": cost_mult,
        "positive_folds": f"{positive_folds}/{n_folds}",
        "all_folds_below_10pct_dd": all(f["max_dd_pct"] < 10.0 for f in folds_out),
        "folds": folds_out,
    }
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "rolling_6fold_report.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    rep = run_6fold_rolling_oos()
    print(
        f"=== 6-FOLD PURGED ROLLING WALK-FORWARD | Positive Folds: {rep['positive_folds']} | "
        f"All DD < 10%: {rep['all_folds_below_10pct_dd']} ==="
    )
    for f in rep["folds"]:
        print(
            f"  Fold {f['fold']} ({f['period']}) | {f['trades']:>3}t | "
            f"Net={f['net_pct']:>+6.2f}% | PF={f['pf']:>4.2f} | MaxDD={f['max_dd_pct']:>5.2f}%"
        )
