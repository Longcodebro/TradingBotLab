"""Domain models thuần Python cho hệ thống giao dịch đa tài sản."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Bar:
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass(frozen=True)
class OrderSignal:
    side: int  # +1 = LONG, -1 = SHORT
    sl_dist: float
    tp_dist: float
    be_trigger_r: float = 1.0  # Dời SL về hòa vốn khi lãi đạt >= 1.0R
    trail_atr_mult: float | None = 2.0  # Dời SL theo đỉnh/đáy (None = không trail)
    trail_start_r: float = 1.2  # Chỉ bắt đầu kéo Trailing sau khi đã đạt >= 1.2R


@dataclass
class Position:
    side: int
    entry_time: int
    entry_price: float
    sl: float
    tp: float
    qty: float
    risk_usd: float
    sl_dist: float
    be_trigger_r: float
    trail_atr_mult: float | None
    trail_start_r: float
    peak_price: float
    be_moved: bool = False


@dataclass(frozen=True)
class Trade:
    entry_time: int
    exit_time: int
    side: int
    entry_price: float
    exit_price: float
    qty: float
    pnl_net: float
    r_multiple: float
    exit_reason: str
