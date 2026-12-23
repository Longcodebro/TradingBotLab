"""Mô hình chi phí giao dịch thực tế Exness (Spread + Commission + Slippage)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CostConfig:
    spread: float
    commission_rate: float  # tỷ lệ trên notional mỗi chiều
    slippage_bps: float  # basis points mỗi chiều


EXNESS_COSTS: dict[str, CostConfig] = {
    "EURUSDm": CostConfig(spread=0.00004, commission_rate=0.000035, slippage_bps=0.2),
    "XAUUSDm": CostConfig(spread=0.15, commission_rate=0.000035, slippage_bps=0.3),
    "BTCUSDm": CostConfig(spread=15.0, commission_rate=0.0004, slippage_bps=2.0),
    "ETHUSDm": CostConfig(spread=1.5, commission_rate=0.0004, slippage_bps=2.0),
}


def get_cost_config(symbol: str) -> CostConfig:
    return EXNESS_COSTS.get(
        symbol, CostConfig(spread=0.0, commission_rate=0.0001, slippage_bps=0.5)
    )
