"""Backtest Engine thuần Python: Zero Look-Ahead, Chi phí thật, SL/TP động."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from core.cost_model import CostConfig, get_cost_config
from core.indicators import compute_atr
from core.models import Bar, OrderSignal, Position, Trade


class StrategyProtocol(Protocol):
    name: str

    def prepare(self, bars: list[Bar]) -> None:
        """Tính trước chỉ báo causal (chỉ đọc <= idx khi gọi on_bar)."""

    def on_bar(self, idx: int, bars: list[Bar]) -> OrderSignal | None:
        """Đọc dữ liệu đến idx (đã đóng) để sinh tín hiệu vào lệnh tại Open idx + 1."""


@dataclass(frozen=True)
class BacktestResult:
    trades: list[Trade]
    net_profit_pct: float
    profit_factor: float
    win_rate_pct: float
    expectancy_r: float
    max_drawdown_pct: float
    worst_daily_loss_pct: float


def compute_prop_risk_mult(equity: float, peak: float, day_start_eq: float) -> float:
    """Chốt chặn Mulham + Smart Risk: tự hạ size khi DD và khóa khi lỗ ngày >= 2.5%."""
    if day_start_eq > 0 and (day_start_eq - equity) / day_start_eq * 100.0 >= 2.5:
        return 0.0
    dd_pct = (peak - equity) / peak * 100.0 if peak > 0 else 0.0
    if dd_pct >= 6.0:
        return 0.25
    if dd_pct >= 3.5:
        return 0.50
    return 1.0


def run_backtest(
    bars: list[Bar],
    strategy: StrategyProtocol,
    symbol: str,
    base_risk_pct: float = 0.35,
    initial_capital: float = 10_000.0,
    max_consec_losses_day: int = 2,
    cost_cfg: CostConfig | None = None,
) -> BacktestResult:
    """Mô phỏng khớp lệnh tại Open(idx+1) từ tín hiệu nến đóng(idx), hỗ trợ SL/TP động."""
    if len(bars) < 50:
        return BacktestResult([], 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    strategy.prepare(bars)
    atr_list = compute_atr(bars, 14)
    costs = cost_cfg or get_cost_config(symbol)

    equity = initial_capital
    peak = initial_capital
    max_dd = 0.0
    trades: list[Trade] = []
    pos: Position | None = None
    pending_sig: OrderSignal | None = None

    cur_day = None
    day_start_eq = initial_capital
    day_consec_losses = 0
    daily_pnl_pct: dict[object, float] = {}

    for i, bar in enumerate(bars):
        day = datetime.fromtimestamp(bar.time, tz=UTC).date()
        if day != cur_day:
            cur_day = day
            day_start_eq = equity
            day_consec_losses = 0

        # 1. Khớp tín hiệu từ nến đóng i-1 tại Open của nến i
        if pending_sig is not None and pos is None:
            sig = pending_sig
            pending_sig = None
            rmult = compute_prop_risk_mult(equity, peak, day_start_eq)
            if rmult > 0 and day_consec_losses < max_consec_losses_day and sig.sl_dist > 0:
                slip = bar.open * (costs.slippage_bps / 10_000.0)
                entry_p = (
                    bar.open + slip + costs.spread * 0.5
                    if sig.side == 1
                    else bar.open - slip - costs.spread * 0.5
                )
                sl_p = entry_p - sig.sl_dist if sig.side == 1 else entry_p + sig.sl_dist
                tp_p = entry_p + sig.tp_dist if sig.side == 1 else entry_p - sig.tp_dist
                risk_usd = equity * (base_risk_pct * rmult / 100.0)
                qty = risk_usd / sig.sl_dist
                pos = Position(
                    side=sig.side,
                    entry_time=bar.time,
                    entry_price=entry_p,
                    sl=sl_p,
                    tp=tp_p,
                    qty=qty,
                    risk_usd=risk_usd,
                    sl_dist=sig.sl_dist,
                    be_trigger_r=sig.be_trigger_r,
                    trail_atr_mult=sig.trail_atr_mult,
                    trail_start_r=sig.trail_start_r,
                    peak_price=entry_p,
                )

        # 2. Quản lý vị thế đang mở (worst-case SL trước TP, sau đó mới dịch chuyển SL động)
        if pos is not None:
            exit_p: float | None = None
            reason = ""
            if pos.side == 1:
                if bar.low <= pos.sl:
                    exit_p = pos.sl
                    reason = "sl_trail" if pos.be_moved else "sl"
                elif bar.high >= pos.tp:
                    exit_p = pos.tp
                    reason = "tp"
                else:
                    pos.peak_price = max(pos.peak_price, bar.high)
                    cur_r = (pos.peak_price - pos.entry_price) / pos.sl_dist
                    if not pos.be_moved and cur_r >= pos.be_trigger_r:
                        pos.sl = max(pos.sl, pos.entry_price + costs.spread)
                        pos.be_moved = True
                    atr_prev = atr_list[i - 1] if i > 0 else math.nan
                    if (
                        pos.trail_atr_mult is not None
                        and cur_r >= pos.trail_start_r
                        and not math.isnan(atr_prev)
                    ):
                        pos.sl = max(pos.sl, pos.peak_price - pos.trail_atr_mult * atr_prev)
            else:
                if bar.high >= pos.sl:
                    exit_p = pos.sl
                    reason = "sl_trail" if pos.be_moved else "sl"
                elif bar.low <= pos.tp:
                    exit_p = pos.tp
                    reason = "tp"
                else:
                    pos.peak_price = min(pos.peak_price, bar.low)
                    cur_r = (pos.entry_price - pos.peak_price) / pos.sl_dist
                    if not pos.be_moved and cur_r >= pos.be_trigger_r:
                        pos.sl = min(pos.sl, pos.entry_price - costs.spread)
                        pos.be_moved = True
                    atr_prev = atr_list[i - 1] if i > 0 else math.nan
                    if (
                        pos.trail_atr_mult is not None
                        and cur_r >= pos.trail_start_r
                        and not math.isnan(atr_prev)
                    ):
                        pos.sl = min(pos.sl, pos.peak_price + pos.trail_atr_mult * atr_prev)

            if exit_p is not None:
                slip = exit_p * (costs.slippage_bps / 10_000.0)
                adj_exit = (
                    exit_p - slip - costs.spread * 0.5
                    if pos.side == 1
                    else exit_p + slip + costs.spread * 0.5
                )
                gross = (
                    (adj_exit - pos.entry_price) * pos.qty
                    if pos.side == 1
                    else (pos.entry_price - adj_exit) * pos.qty
                )
                comm = (pos.entry_price + adj_exit) * pos.qty * costs.commission_rate
                net = gross - comm
                pct = (net / equity) * 100.0
                r_mult = net / pos.risk_usd
                equity += net
                peak = max(peak, equity)
                max_dd = max(max_dd, (peak - equity) / peak * 100.0)
                daily_pnl_pct[day] = daily_pnl_pct.get(day, 0.0) + pct
                day_consec_losses = (day_consec_losses + 1) if net < 0 else 0
                trades.append(
                    Trade(
                        entry_time=pos.entry_time,
                        exit_time=bar.time,
                        side=pos.side,
                        entry_price=pos.entry_price,
                        exit_price=adj_exit,
                        qty=pos.qty,
                        pnl_net=net,
                        r_multiple=r_mult,
                        exit_reason=reason,
                    )
                )
                pos = None
                continue

        # 3. Nếu chưa có vị thế ở cuối nến đóng i, hỏi chiến lược (chỉ đọc <= i)
        if pos is None and i < len(bars) - 1:
            pending_sig = strategy.on_bar(i, bars)

    gw = sum(t.pnl_net for t in trades if t.pnl_net > 0)
    gl = abs(sum(t.pnl_net for t in trades if t.pnl_net < 0))
    pf = (gw / gl) if gl > 0 else (99.0 if gw > 0 else 0.0)
    wr = (sum(1 for t in trades if t.pnl_net > 0) / len(trades) * 100.0) if trades else 0.0
    exp_r = (sum(t.r_multiple for t in trades) / len(trades)) if trades else 0.0
    net_pct = (equity - initial_capital) / initial_capital * 100.0
    worst_day = min(daily_pnl_pct.values(), default=0.0)
    return BacktestResult(
        trades=trades,
        net_profit_pct=round(net_pct, 2),
        profit_factor=round(pf, 2),
        win_rate_pct=round(wr, 1),
        expectancy_r=round(exp_r, 3),
        max_drawdown_pct=round(max_dd, 2),
        worst_daily_loss_pct=round(worst_day, 2),
    )
