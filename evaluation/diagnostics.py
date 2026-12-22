"""
Chẩn đoán nguyên nhân lỗ/lãi của từng bot CHỈ TRÊN TẬP TRAIN (70%) để tránh rò rỉ OOS.
Mổ xẻ: Cost Drag, Phiên giao dịch UTC, Long/Short, SL sớm, và Ma trận (Bot x Regime).
"""

from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from core.backtester import BacktestResult
from datasets.loader import load_bars_from_csv
from datasets.splitter import split_chronological
from evaluation.runner import load_json_config, run_single_backtest
from evaluation.walk_forward import build_default_bots, resolve_default_csv
from regime.hysteresis import apply_hysteresis
from regime.rule_detector import RuleBasedRegimeDetector


def _utc_session(ts: int) -> str:
    h = datetime.fromtimestamp(ts, tz=UTC).hour
    if 0 <= h < 7:
        return "Asia(00-06)"
    if 7 <= h < 13:
        return "London(07-12)"
    if 13 <= h < 18:
        return "NY(13-17)"
    return "Late(18-23)"


def _summarize_trades(trades: list) -> str:
    if not trades:
        return "0t"
    n = len(trades)
    wins = sum(1 for t in trades if t.pnl_net > 0)
    net = sum(t.pnl_net for t in trades)
    r_vals = [t.r_multiple for t in trades if t.r_multiple is not None]
    avg_r = sum(r_vals) / len(r_vals) if r_vals else 0.0
    return f"{n:>3}t | WR={wins / n * 100:>4.1f}% | Net=${net:>+7.1f} | ExpR={avg_r:>+5.2f}R"


def diagnose_bot_on_train(
    bot_id: str,
    res: BacktestResult,
    regime_by_time: dict[int, str],
    bar_seconds: int = 3600,
) -> None:
    trades = res.trades
    gross = sum(t.pnl_gross for t in trades)
    net = sum(t.pnl_net for t in trades)
    comm = sum(t.commission for t in trades)
    slip = sum(t.slippage_cost for t in trades)
    quick_sl = sum(
        1
        for t in trades
        if t.exit_reason == "sl" and (t.exit_time - t.entry_time) <= bar_seconds * 2
    )
    total_sl = sum(1 for t in trades if t.exit_reason == "sl")

    print(f"\n============= {bot_id.upper()} (TRAIN ONLY: {len(trades)} trades) =============")
    print(
        f"  Cost Drag: Gross=${gross:+.2f} | Net=${net:+.2f} | "
        f"Comm=${comm:.2f} | Slip+Spread=${slip:.2f} | QuickSL(<=2bars)={quick_sl}/{total_sl}"
    )

    # 1. Theo chiều Long/Short
    by_side: dict[str, list] = defaultdict(list)
    for t in trades:
        by_side[t.side].append(t)
    print("  By Side:")
    for side in ("long", "short"):
        print(f"    {side:<6}: {_summarize_trades(by_side[side])}")

    # 2. Theo phiên giao dịch UTC
    by_sess: dict[str, list] = defaultdict(list)
    for t in trades:
        by_sess[_utc_session(t.entry_time)].append(t)
    print("  By UTC Session:")
    for sess in ("Asia(00-06)", "London(07-12)", "NY(13-17)", "Late(18-23)"):
        print(f"    {sess:<14}: {_summarize_trades(by_sess[sess])}")

    # 3. Theo Regime tại thời điểm vào lệnh
    by_reg: dict[str, list] = defaultdict(list)
    for t in trades:
        by_reg[regime_by_time.get(t.entry_time, "UNKNOWN")].append(t)
    print("  By Regime at Entry:")
    for reg in ("TREND_UP", "TREND_DOWN", "RANGE", "NO_TRADE"):
        print(f"    {reg:<12}: {_summarize_trades(by_reg[reg])}")


def run_train_diagnostics(csv_path: str | Path | None = None, symbol: str = "EURUSDm") -> None:
    wf_cfg = load_json_config("walk_forward.json")
    path = Path(csv_path) if csv_path else resolve_default_csv(symbol[:6])[0]
    bars = load_bars_from_csv(path)
    split = split_chronological(
        bars,
        train_ratio=float(wf_cfg.get("train_ratio", 0.7)),
        purge_bars=int(wf_cfg.get("purge_bars", 50)),
    )

    train_bars = split.train
    detector = RuleBasedRegimeDetector()
    confirmed = apply_hysteresis(detector.detect_series(train_bars), min_confirm_bars=3)
    regime_by_time = {train_bars[i].time: confirmed[i].value for i in range(len(train_bars))}

    print(f"=== TRAIN DIAGNOSTICS | {symbol} | File={path.name} | TrainBars={len(train_bars)} ===")
    for bot in build_default_bots():
        res = run_single_backtest(train_bars, type(bot)({}), symbol=symbol)
        diagnose_bot_on_train(bot.id, res, regime_by_time)


if __name__ == "__main__":
    run_train_diagnostics()
