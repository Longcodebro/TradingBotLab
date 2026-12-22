import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.backtester import BacktestResult


@dataclass(frozen=True, slots=True)
class ScorecardRow:
    bot_id: str
    bot_name: str
    symbol: str
    train_trades: int
    train_net_pct: float
    train_pf: float
    train_dd_pct: float
    oos_trades: int
    oos_net_pct: float
    oos_win_rate: float
    oos_pf: float
    oos_exp_r: float
    oos_dd_pct: float
    oos_prop_verdict: str
    verdict: str  # "PASS" | "FAIL"
    reasons: str


def evaluate_scorecard(
    bot_id: str,
    bot_name: str,
    symbol: str,
    train_res: BacktestResult,
    oos_res: BacktestResult,
    criteria: dict[str, Any],
) -> ScorecardRow:
    failures: list[str] = []
    min_oos_trades = int(criteria.get("min_oos_trades", 30))
    min_total_trades = int(criteria.get("min_total_trades", 100))
    min_pf = float(criteria.get("min_oos_profit_factor", 1.15))
    min_exp_r = float(criteria.get("min_oos_expectancy_r", 0.05))
    max_dd = float(criteria.get("max_oos_drawdown_pct", 8.0))
    no_breach = bool(criteria.get("require_prop_firm_no_breach", True))

    total_trades = train_res.metrics.total_trades + oos_res.metrics.total_trades
    om = oos_res.metrics

    if om.total_trades < min_oos_trades:
        failures.append(f"oos_trades {om.total_trades} < {min_oos_trades}")
    if total_trades < min_total_trades:
        failures.append(f"total_trades {total_trades} < {min_total_trades}")
    if om.profit_factor < min_pf:
        failures.append(f"oos_pf {om.profit_factor} < {min_pf}")
    if om.avg_r_multiple < min_exp_r:
        failures.append(f"oos_exp_r {om.avg_r_multiple} < {min_exp_r}")
    if om.max_drawdown_pct > max_dd:
        failures.append(f"oos_dd {om.max_drawdown_pct}% > {max_dd}%")
    if no_breach and oos_res.prop_summary.verdict == "FAIL":
        failures.append("prop_firm_breach")

    verdict = "PASS" if not failures else "FAIL"
    return ScorecardRow(
        bot_id=bot_id,
        bot_name=bot_name,
        symbol=symbol,
        train_trades=train_res.metrics.total_trades,
        train_net_pct=train_res.metrics.net_profit_pct,
        train_pf=train_res.metrics.profit_factor,
        train_dd_pct=train_res.metrics.max_drawdown_pct,
        oos_trades=om.total_trades,
        oos_net_pct=om.net_profit_pct,
        oos_win_rate=om.win_rate,
        oos_pf=om.profit_factor,
        oos_exp_r=om.avg_r_multiple,
        oos_dd_pct=om.max_drawdown_pct,
        oos_prop_verdict=oos_res.prop_summary.verdict,
        verdict=verdict,
        reasons="; ".join(failures) if failures else "OK",
    )


def write_scorecard_csv(rows: list[ScorecardRow], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(ScorecardRow.__dataclass_fields__.keys())
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: getattr(r, k) for k in fieldnames})
