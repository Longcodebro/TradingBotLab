from collections.abc import Sequence
from dataclasses import dataclass, field

from core.bar_view import BarWindow
from core.cost_model import CostModel
from core.metrics import BacktestMetrics, EquityPoint, TradeRecord, compute_metrics
from core.models import Bar
from core.prop_firm import PropFirmEvaluator, PropFirmRules, PropFirmSummary
from core.strategy_base import BaseStrategy, OrderIntent, StrategyContext


@dataclass(frozen=True, slots=True)
class BacktestConfig:
    initial_capital: float = 10_000.0
    sizing_mode: str = "risk_pct"  # "risk_pct" | "equity_pct" | "fixed_usd"
    sizing_value: float = 1.0      # 1% risk hoặc 10% equity hoặc $1000
    intrabar_policy: str = "worst_case"  # "worst_case" | "heuristic_ohlc"
    cost_model: CostModel = field(default_factory=CostModel)
    prop_rules: PropFirmRules = field(default_factory=PropFirmRules)


@dataclass(slots=True)
class _OpenPosition:
    side: str  # "long" | "short"
    entry_time: int
    raw_entry_price: float
    entry_price: float
    qty: float
    sl: float | None
    tp: float | None
    entry_fee: float
    entry_slippage: float
    initial_risk_usd: float | None
    tag: str


@dataclass(frozen=True, slots=True)
class ChartMarker:
    time: int
    position: str  # "belowBar" | "aboveBar"
    color: str
    shape: str     # "arrowUp" | "arrowDown" | "circle"
    text: str


@dataclass(frozen=True, slots=True)
class BacktestResult:
    metrics: BacktestMetrics
    prop_summary: PropFirmSummary
    equity_curve: list[EquityPoint]
    trades: list[TradeRecord]
    markers: list[ChartMarker]
    logs: list[str]


class BacktestEngine:
    """Event-driven bar-by-bar backtester đảm bảo 0 look-ahead và worst-case SL/TP."""

    def run(
        self,
        bars: Sequence[Bar],
        strategy: BaseStrategy,
        config: BacktestConfig,
    ) -> BacktestResult:
        if len(bars) < 2:
            raise ValueError("Need at least 2 candles to run backtest")

        # Chiến lược có thể tính trước chuỗi indicator causal trên mảng dữ liệu đầu vào
        strategy.prepare(bars)

        cash = config.initial_capital
        pos: _OpenPosition | None = None
        pending: list[OrderIntent] = []
        trades: list[TradeRecord] = []
        markers: list[ChartMarker] = []
        equity_curve: list[EquityPoint] = []
        logs: list[str] = []
        prop_eval = PropFirmEvaluator(config.initial_capital, config.prop_rules)

        for i, bar in enumerate(bars):
            # Bước 1: Thực thi lệnh chờ từ nến i - 1 tại giá Open nến i
            for intent in pending:
                if intent.action == "close" and pos is not None:
                    cash = self._close_pos(
                        pos, bar.time, bar.open, "signal", cash, config, trades, markers
                    )
                    pos = None
                elif intent.action in ("buy", "sell"):
                    want_side = "long" if intent.action == "buy" else "short"
                    if pos is not None and pos.side != want_side:
                        cash = self._close_pos(
                            pos, bar.time, bar.open, "reverse", cash, config, trades, markers
                        )
                        pos = None
                    if pos is None:
                        opened, cash = self._open_pos(want_side, bar, intent, cash, config, markers)
                        pos = opened
            pending.clear()

            # Bước 2: Kiểm tra chạm SL / TP ngay trong cây nến i
            if pos is not None:
                exit_hit = self._check_sl_tp(pos, bar, config.intrabar_policy)
                if exit_hit is not None:
                    raw_exit_p, reason = exit_hit
                    cash = self._close_pos(
                        pos, bar.time, raw_exit_p, reason, cash, config, trades, markers
                    )
                    pos = None

            # Bước 3: Mark-to-market Equity & kiểm tra luật Prop Firm
            unrealized = 0.0
            if pos is not None:
                diff = (bar.close - pos.entry_price) if pos.side == "long" else (
                    pos.entry_price - bar.close
                )
                unrealized = diff * pos.qty
            current_eq = cash + unrealized
            equity_curve.append(EquityPoint(time=bar.time, equity=round(current_eq, 2)))
            prop_eval.record(bar.time, current_eq)

            # Bước 4: Gọi on_bar với BarWindow khóa cứng tới chỉ số i
            window = BarWindow(bars, end_idx=i)
            ctx = StrategyContext(
                idx=i,
                bars=window,
                position_side=pos.side if pos else None,
                equity=current_eq,
                logs=logs,
            )
            strategy.on_bar(ctx)
            pending.extend(ctx.consume_intents())

        # Bước 5: Tất toán vị thế còn mở ở cây nến cuối cùng
        if pos is not None:
            last_bar = bars[-1]
            cash = self._close_pos(
                pos, last_bar.time, last_bar.close, "end_of_data", cash, config, trades, markers
            )
            equity_curve[-1] = EquityPoint(time=last_bar.time, equity=round(cash, 2))
            prop_eval.record(last_bar.time, cash)

        metrics = compute_metrics(config.initial_capital, equity_curve, trades)
        return BacktestResult(
            metrics=metrics,
            prop_summary=prop_eval.summarize(),
            equity_curve=equity_curve,
            trades=trades,
            markers=markers,
            logs=logs,
        )

    def _open_pos(
        self,
        side: str,
        bar: Bar,
        intent: OrderIntent,
        cash: float,
        config: BacktestConfig,
        markers: list[ChartMarker],
    ) -> tuple[_OpenPosition | None, float]:
        is_buy = side == "long"
        fill_price = config.cost_model.apply_price(bar.open, is_buy=is_buy)
        if fill_price <= 0:
            return None, cash

        qty = intent.qty
        risk_usd: float | None = None
        if qty is None:
            if config.sizing_mode == "risk_pct" and intent.sl is not None:
                stop_dist = abs(fill_price - intent.sl)
                if stop_dist > 1e-9:
                    risk_usd = max(cash, 0.0) * (config.sizing_value / 100.0)
                    qty = risk_usd / stop_dist
            if qty is None:
                if config.sizing_mode == "fixed_usd":
                    notional = config.sizing_value
                else:
                    pct = config.sizing_value if config.sizing_mode == "equity_pct" else 10.0
                    notional = max(cash, 0.0) * (pct / 100.0)
                qty = notional / fill_price

        if qty <= 0:
            return None, cash

        if risk_usd is None and intent.sl is not None:
            risk_usd = abs(fill_price - intent.sl) * qty

        fee = config.cost_model.compute_commission(fill_price, qty)
        slip_cost = abs(fill_price - bar.open) * qty
        new_cash = cash - fee

        markers.append(
            ChartMarker(
                time=bar.time,
                position="belowBar" if is_buy else "aboveBar",
                color="#089981" if is_buy else "#F23645",
                shape="arrowUp" if is_buy else "arrowDown",
                text="LONG" if is_buy else "SHORT",
            )
        )
        return (
            _OpenPosition(
                side=side,
                entry_time=bar.time,
                raw_entry_price=bar.open,
                entry_price=fill_price,
                qty=qty,
                sl=intent.sl,
                tp=intent.tp,
                entry_fee=fee,
                entry_slippage=slip_cost,
                initial_risk_usd=risk_usd,
                tag=intent.tag,
            ),
            new_cash,
        )

    def _check_sl_tp(
        self,
        pos: _OpenPosition,
        bar: Bar,
        policy: str,
    ) -> tuple[float, str] | None:
        if pos.side == "long":
            hit_sl = pos.sl is not None and bar.low <= pos.sl
            hit_tp = pos.tp is not None and bar.high >= pos.tp
        else:
            hit_sl = pos.sl is not None and bar.high >= pos.sl
            hit_tp = pos.tp is not None and bar.low <= pos.tp

        if hit_sl and hit_tp:
            assert pos.sl is not None and pos.tp is not None
            if policy == "heuristic_ohlc":
                bullish = bar.close >= bar.open
                if (pos.side == "long" and not bullish) or (pos.side == "short" and bullish):
                    return (pos.tp, "tp")
            # Mặc định worst_case: luôn ưu tiên SL chạm trước để chống kết quả ảo
            return (pos.sl, "sl")

        if hit_sl and pos.sl is not None:
            return (pos.sl, "sl")
        if hit_tp and pos.tp is not None:
            return (pos.tp, "tp")
        return None

    def _close_pos(
        self,
        pos: _OpenPosition,
        exit_time: int,
        raw_exit_price: float,
        reason: str,
        cash: float,
        config: BacktestConfig,
        trades: list[TradeRecord],
        markers: list[ChartMarker],
    ) -> float:
        is_buy_close = pos.side == "short"
        fill_exit = config.cost_model.apply_price(raw_exit_price, is_buy=is_buy_close)
        exit_fee = config.cost_model.compute_commission(fill_exit, pos.qty)
        exit_slip = abs(fill_exit - raw_exit_price) * pos.qty

        pnl_gross = (
            (fill_exit - pos.entry_price) * pos.qty
            if pos.side == "long"
            else (pos.entry_price - fill_exit) * pos.qty
        )
        total_fee = pos.entry_fee + exit_fee
        # PnL gross trước phí khớp lệnh, PnL net đã trừ cả phí mở & đóng
        pnl_net = pnl_gross - total_fee
        notional = max(pos.entry_price * pos.qty, 1e-9)
        pnl_pct = pnl_net / notional * 100.0
        r_mult = (
            round(pnl_net / pos.initial_risk_usd, 2)
            if (pos.initial_risk_usd and pos.initial_risk_usd > 1e-9)
            else None
        )

        trades.append(
            TradeRecord(
                trade_no=len(trades) + 1,
                side=pos.side,
                entry_time=pos.entry_time,
                entry_price=round(pos.entry_price, 6),
                exit_time=exit_time,
                exit_price=round(fill_exit, 6),
                qty=round(pos.qty, 6),
                sl_price=pos.sl,
                tp_price=pos.tp,
                commission=round(total_fee, 4),
                slippage_cost=round(pos.entry_slippage + exit_slip, 4),
                pnl_gross=round(pnl_gross, 2),
                pnl_net=round(pnl_net, 2),
                pnl_pct=round(pnl_pct, 2),
                r_multiple=r_mult,
                exit_reason=reason,
                tag=pos.tag,
            )
        )
        markers.append(
            ChartMarker(
                time=exit_time,
                position="aboveBar" if pos.side == "long" else "belowBar",
                color="#089981" if pnl_net >= 0 else "#F23645",
                shape="circle",
                text=f"EXIT {reason.upper()}",
            )
        )
        return cash + pnl_gross - exit_fee
