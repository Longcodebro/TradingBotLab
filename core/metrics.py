import math
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TradeRecord:
    trade_no: int
    side: str  # "long" | "short"
    entry_time: int
    entry_price: float
    exit_time: int
    exit_price: float
    qty: float
    sl_price: float | None
    tp_price: float | None
    commission: float
    slippage_cost: float
    pnl_gross: float
    pnl_net: float
    pnl_pct: float
    r_multiple: float | None
    exit_reason: str
    tag: str = ""


@dataclass(frozen=True, slots=True)
class EquityPoint:
    time: int
    equity: float


@dataclass(frozen=True, slots=True)
class BacktestMetrics:
    initial_capital: float
    final_equity: float
    net_profit: float
    net_profit_pct: float
    gross_profit: float
    gross_loss: float
    profit_factor: float
    win_rate: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    max_drawdown: float
    max_drawdown_pct: float
    sharpe_ratio: float
    expectancy: float
    avg_r_multiple: float


def compute_metrics(
    initial_capital: float,
    equity_curve: Sequence[EquityPoint],
    trades: Sequence[TradeRecord],
) -> BacktestMetrics:
    final_eq = equity_curve[-1].equity if equity_curve else initial_capital
    net_profit = final_eq - initial_capital
    net_profit_pct = (net_profit / initial_capital * 100.0) if initial_capital > 0 else 0.0

    wins = [t for t in trades if t.pnl_net > 0]
    losses = [t for t in trades if t.pnl_net <= 0]
    gross_profit = sum(t.pnl_net for t in wins)
    gross_loss = abs(sum(t.pnl_net for t in losses))
    profit_factor = (
        round(gross_profit / gross_loss, 2)
        if gross_loss > 1e-9
        else (99.99 if gross_profit > 0 else 0.0)
    )
    total = len(trades)
    win_rate = (len(wins) / total * 100.0) if total > 0 else 0.0
    expectancy = (net_profit / total) if total > 0 else 0.0

    r_vals = [t.r_multiple for t in trades if t.r_multiple is not None]
    avg_r = (sum(r_vals) / len(r_vals)) if r_vals else 0.0

    peak = initial_capital
    max_dd = 0.0
    max_dd_pct = 0.0
    returns: list[float] = []
    prev_eq = initial_capital

    for pt in equity_curve:
        peak = max(peak, pt.equity)
        dd = peak - pt.equity
        dd_pct = (dd / peak * 100.0) if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
        max_dd_pct = max(max_dd_pct, dd_pct)
        if prev_eq > 0:
            returns.append((pt.equity - prev_eq) / prev_eq)
        prev_eq = pt.equity

    sharpe = 0.0
    if len(returns) > 2:
        mean_r = sum(returns) / len(returns)
        var_r = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1)
        std_r = math.sqrt(var_r)
        if std_r > 1e-12:
            sharpe = (mean_r / std_r) * math.sqrt(252.0)

    return BacktestMetrics(
        initial_capital=round(initial_capital, 2),
        final_equity=round(final_eq, 2),
        net_profit=round(net_profit, 2),
        net_profit_pct=round(net_profit_pct, 2),
        gross_profit=round(gross_profit, 2),
        gross_loss=round(gross_loss, 2),
        profit_factor=profit_factor,
        win_rate=round(win_rate, 2),
        total_trades=total,
        winning_trades=len(wins),
        losing_trades=len(losses),
        max_drawdown=round(max_dd, 2),
        max_drawdown_pct=round(max_dd_pct, 2),
        sharpe_ratio=round(sharpe, 2),
        expectancy=round(expectancy, 2),
        avg_r_multiple=round(avg_r, 2),
    )
