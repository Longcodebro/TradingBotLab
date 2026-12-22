import argparse
import json
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bots.liquidity_sweep import LiquiditySweepStrategy
from bots.range_mean_reversion import RangeMeanReversionStrategy
from bots.trend_pullback import TrendPullbackStrategy
from bots.volatility_breakout import VolatilityBreakoutStrategy
from core.strategy_base import BaseStrategy
from datasets.loader import load_bars_from_csv
from datasets.splitter import split_chronological
from evaluation.runner import load_json_config, run_single_backtest
from evaluation.scorecard import ScorecardRow, evaluate_scorecard, write_scorecard_csv
from regime.hysteresis import apply_hysteresis
from regime.rule_detector import RuleBasedRegimeDetector
from router.regime_router import RegimeRouterStrategy

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "datasets" / "raw"
REPORTS_DIR = ROOT_DIR / "evaluation" / "reports"
DEFAULT_SAMPLE_CSV = ROOT_DIR / "datasets" / "sample" / "EURUSDm_15m_exness_sample.csv"


def resolve_default_csv(symbol_prefix: str = "EURUSD") -> tuple[Path, str]:
    """Ưu tiên file CSV thật mới nhất trong datasets/raw/, nếu chưa có mới fallback sample."""
    if RAW_DIR.exists():
        matches = sorted(
            (p for p in RAW_DIR.glob("*.csv") if symbol_prefix.lower() in p.name.lower()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not matches:
            matches = sorted(RAW_DIR.glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
        if matches:
            return matches[0], "REAL"
    return DEFAULT_SAMPLE_CSV, "SAMPLE"


def build_default_bots() -> list[BaseStrategy]:
    return [
        TrendPullbackStrategy({}),
        RangeMeanReversionStrategy({}),
        VolatilityBreakoutStrategy({}),
        LiquiditySweepStrategy({}),
        RegimeRouterStrategy({}),
    ]


def run_walk_forward_suite(
    csv_path: str | Path | None = None,
    symbol: str = "EURUSDm",
) -> dict[str, Any]:
    wf_cfg = load_json_config("walk_forward.json")
    train_ratio = float(wf_cfg.get("train_ratio", 0.7))
    purge_bars = int(wf_cfg.get("purge_bars", 50))
    criteria = dict(wf_cfg.get("pass_criteria", {}))

    if csv_path is None:
        resolved_path, dataset_kind = resolve_default_csv(symbol[:6])
    else:
        resolved_path = Path(csv_path)
        dataset_kind = "REAL" if RAW_DIR in resolved_path.resolve().parents else "CUSTOM"

    bars = load_bars_from_csv(resolved_path)
    split = split_chronological(bars, train_ratio=train_ratio, purge_bars=purge_bars)

    # Thống kê phân bố Regime trên toàn chuỗi dữ liệu
    detector = RuleBasedRegimeDetector()
    confirmed_regimes = apply_hysteresis(detector.detect_series(bars), min_confirm_bars=3)
    regime_counts = dict(Counter(st.value for st in confirmed_regimes))
    current_regime = confirmed_regimes[-1].value if confirmed_regimes else "NO_TRADE"

    rows: list[ScorecardRow] = []
    for bot in build_default_bots():
        # Khởi tạo instance riêng cho Train và OOS để đảm bảo không rò trạng thái
        train_bot = type(bot)({})
        oos_bot = type(bot)({})
        train_res = run_single_backtest(split.train, train_bot, symbol=symbol)
        oos_res = run_single_backtest(split.oos, oos_bot, symbol=symbol)
        rows.append(
            evaluate_scorecard(
                bot_id=bot.id,
                bot_name=bot.name,
                symbol=symbol,
                train_res=train_res,
                oos_res=oos_res,
                criteria=criteria,
            )
        )

    now_tag = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    csv_out = REPORTS_DIR / f"walk_forward_{symbol}_{now_tag}.csv"
    write_scorecard_csv(rows, csv_out)

    summary = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "symbol": symbol,
        "dataset_kind": dataset_kind,
        "dataset_path": str(resolved_path.name),
        "total_bars": len(bars),
        "train_bars": len(split.train),
        "purge_bars": split.purge_bars,
        "oos_bars": len(split.oos),
        "current_regime": current_regime,
        "regime_distribution": regime_counts,
        "report_csv": csv_out.name,
        "rows": [asdict(r) for r in rows],
    }

    latest_json = REPORTS_DIR / "latest_summary.json"
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    latest_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Walk-Forward benchmark on TradingBotLab")
    parser.add_argument("--csv", type=str, default=None, help="Đường dẫn file CSV OHLCV")
    parser.add_argument("--symbol", type=str, default="EURUSDm", help="Mã trong markets.json")
    args = parser.parse_args()

    result = run_walk_forward_suite(csv_path=args.csv, symbol=args.symbol)
    print(
        f"Walk-Forward done | Symbol={result['symbol']} | Source={result['dataset_kind']} "
        f"({result['dataset_path']}) | Report={result['report_csv']}"
    )
    print(f"Current Regime: {result['current_regime']} | Dist: {result['regime_distribution']}")
    for r in result["rows"]:
        print(
            f"  - {r['bot_id']:<22} | Train: {r['train_trades']:>2}t {r['train_net_pct']:>+6.2f}% "
            f"| OOS: {r['oos_trades']:>2}t {r['oos_net_pct']:>+6.2f}% PF={r['oos_pf']:<4} "
            f"DD={r['oos_dd_pct']}% | {r['verdict']} ({r['reasons']})"
        )
