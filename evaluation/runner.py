import json
from pathlib import Path
from typing import Any

from core.backtester import BacktestConfig, BacktestEngine, BacktestResult
from core.cost_model import CostModel
from core.models import Bar
from core.prop_firm import PropFirmRules
from core.strategy_base import BaseStrategy

CONFIGS_DIR = Path(__file__).resolve().parent.parent / "configs"


def load_json_config(name: str) -> dict[str, Any]:
    path = CONFIGS_DIR / name
    return dict(json.loads(path.read_text(encoding="utf-8")))


def build_backtest_config(symbol: str = "EURUSDm") -> BacktestConfig:
    markets = load_json_config("markets.json").get("markets", {})
    mkt = markets.get(symbol, {"commission_rate": 0.0004, "slippage_bps": 2.0, "spread": 0.0})
    prop = load_json_config("prop_firm_rules.json")
    pr = prop.get("prop_rules", {})

    return BacktestConfig(
        initial_capital=float(prop.get("initial_capital", 10_000.0)),
        sizing_mode=str(prop.get("sizing_mode", "risk_pct")),
        sizing_value=float(prop.get("sizing_value", 0.5)),
        intrabar_policy=str(prop.get("intrabar_policy", "worst_case")),
        cost_model=CostModel(
            commission_rate=float(mkt.get("commission_rate", 0.0004)),
            slippage_bps=float(mkt.get("slippage_bps", 2.0)),
            spread=float(mkt.get("spread", 0.0)),
        ),
        prop_rules=PropFirmRules(
            enabled=bool(pr.get("enabled", True)),
            max_daily_loss_pct=float(pr.get("max_daily_loss_pct", 5.0)),
            max_total_dd_pct=float(pr.get("max_total_dd_pct", 10.0)),
            profit_target_pct=float(pr.get("profit_target_pct", 8.0)),
        ),
    )


def run_single_backtest(
    bars: list[Bar],
    strategy: BaseStrategy,
    symbol: str = "EURUSDm",
    config: BacktestConfig | None = None,
) -> BacktestResult:
    cfg = config or build_backtest_config(symbol)
    return BacktestEngine().run(bars=bars, strategy=strategy, config=cfg)
