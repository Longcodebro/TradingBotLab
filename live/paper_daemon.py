"""Local Live Paper/Demo Forward-Test Engine & Survival Ledger (CẤM TUYỆT ĐỐI TÀI KHOẢN LIVE)."""

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bots.connors_rsi2 import ConnorsRsi2PullbackStrategy
from core.indicators import compute_atr, compute_rsi, compute_sma
from core.models import Bar
from core.risk_guard import RiskGuardConfig, compute_risk_multiplier
from datasets.fetch_yahoo import fetch_yahoo_ohlcv
from datasets.loader import load_bars_from_csv
from evaluation.prop_challenge_sim import SURVIVAL_PORTFOLIO_LEGS, SurvivalLeg
from evaluation.runner import build_backtest_config, run_single_backtest
from evaluation.walk_forward import RAW_DIR, REPORTS_DIR
from features.structure import compute_donchian

STATE_DIR = Path(__file__).resolve().parent / "state"
LIVE_STATUS_JSON = STATE_DIR / "live_survival_status.json"
HEARTBEAT_LOG = STATE_DIR / "heartbeat.jsonl"

MONTHLY_SURVIVAL_BURN_USD = 110.0  # $100 phí sống + $10 tiền điện
PROP_PROFIT_SPLIT = 0.80

YAHOO_DAILY_MAP: dict[str, tuple[str, str]] = {
    "XAUUSDm": ("GC=F", "XAUUSD_1d_yahoo.csv"),
    "BTCUSDm": ("BTC-USD", "BTCUSD_1d_yahoo.csv"),
    "USOILm": ("CL=F", "USOIL_1d_yahoo.csv"),
    "USDJPYm": ("JPY=X", "USDJPY_1d_yahoo.csv"),
    "NAS100m": ("^NDX", "NAS100_1d_yahoo.csv"),
}


class LiveAccountForbiddenError(RuntimeError):
    """Ném lỗi ngay lập tức nếu phát hiện cấu hình tài khoản tiền thật (Real/Live)."""


def assert_demo_only_guardrail(mode: str, server_name: str = "LOCAL_PAPER_DEMO") -> None:
    """Chốt chặn an toàn 2 lớp: chỉ cho phép chạy Paper cục bộ hoặc MT5 Demo/Trial."""
    norm_mode = mode.strip().upper()
    norm_srv = server_name.strip().upper()
    if norm_mode not in ("LOCAL_PAPER", "EXNESS_MT5_DEMO"):
        raise LiveAccountForbiddenError(f"Forbidden execution mode: {mode}")
    if "REAL" in norm_srv or "LIVE" in norm_srv:
        raise LiveAccountForbiddenError(f"Live broker server forbidden: {server_name}")
    if not ("DEMO" in norm_srv or "TRIAL" in norm_srv or "PAPER" in norm_srv):
        msg = f"Server must explicitly be Demo/Trial/Paper: {server_name}"
        raise LiveAccountForbiddenError(msg)


def refresh_latest_daily_bars() -> dict[str, str]:
    """Kéo nến mới nhất từ Yahoo về datasets/raw/; nếu mạng chập chờn thì giữ cache cũ an toàn."""
    sync_status: dict[str, str] = {}
    for sym, (ticker, fname) in YAHOO_DAILY_MAP.items():
        try:
            fetch_yahoo_ohlcv(ticker=ticker, interval="1d", range_str="10y", out_name=fname)
            sync_status[sym] = "LIVE_SYNCED"
        except Exception as exc:  # pragma: no cover - bảo vệ mạng chập chờn
            sync_status[sym] = f"CACHED ({type(exc).__name__})"
    return sync_status


def _inspect_open_position_for_leg(
    bars: list[Bar],
    leg: SurvivalLeg,
    account_capital: float,
    risk_mult: float,
) -> dict[str, Any] | None:
    """Dò trạng thái vị thế ĐANG MỞ ở cây nến mới nhất (không bị đóng ép bởi end_of_data)."""
    if len(bars) < 220:
        return None
    recent_bars = bars[-260:]
    atr = compute_atr(recent_bars, 14)
    effective_risk_pct = leg.risk_pct * risk_mult

    if leg.bot_cls is ConnorsRsi2PullbackStrategy:
        sma_t = compute_sma(recent_bars, int(leg.params.get("sma_trend", 200)))
        sma_x = compute_sma(recent_bars, int(leg.params.get("sma_exit", 5)))
        rsi2 = compute_rsi(recent_bars, 2)
        rsi_thr = float(leg.params.get("rsi_entry", 10.0))
        sl_mult = float(leg.params.get("atr_sl_mult", 2.5))

        open_pos: dict[str, Any] | None = None
        for i in range(205, len(recent_bars)):
            b = recent_bars[i]
            if any(math.isnan(v) for v in (sma_t[i], sma_x[i], rsi2[i], atr[i])):
                continue
            if open_pos is not None:
                if b.low <= open_pos["hard_sl"] or b.close > sma_x[i]:
                    open_pos = None
                else:
                    open_pos["exit_trigger"] = round(sma_x[i], 5)
                continue
            if b.close > sma_t[i] and rsi2[i] <= rsi_thr:
                sl_dist = max(atr[i], b.close * 0.001) * sl_mult
                risk_usd = account_capital * (effective_risk_pct / 100.0)
                qty = risk_usd / max(sl_dist, 1e-9)
                open_pos = {
                    "leg": leg.label,
                    "symbol": leg.symbol,
                    "side": "LONG",
                    "entry_date": datetime.fromtimestamp(b.time, tz=UTC).strftime("%Y-%m-%d"),
                    "entry_price": round(b.close, 5),
                    "last_price": round(recent_bars[-1].close, 5),
                    "hard_sl": round(b.close - sl_dist, 5),
                    "exit_trigger": round(sma_x[-1], 5),
                    "qty": qty,
                }
        if open_pos is not None:
            last_p = recent_bars[-1].close
            pnl = (last_p - open_pos["entry_price"]) * open_pos["qty"]
            open_pos["unrealized_usd"] = round(pnl, 2)
            del open_pos["qty"]
        return open_pos

    # CTA Trailing Trend
    ep = int(leg.params.get("entry_period", 20))
    xp = int(leg.params.get("exit_period", 10))
    sl_m = float(leg.params.get("atr_sl_mult", 2.0))
    tr_m = float(leg.params.get("trail_atr_mult", 2.5))
    e_hi, e_lo = compute_donchian(recent_bars, ep)
    x_hi, x_lo = compute_donchian(recent_bars, xp)

    pos: dict[str, Any] | None = None
    for i in range(max(ep, xp, 20) + 1, len(recent_bars)):
        b = recent_bars[i]
        if any(math.isnan(v) for v in (atr[i], e_hi[i], e_lo[i], x_hi[i], x_lo[i])):
            continue
        if pos is not None:
            if pos["side"] == "LONG":
                if b.low <= pos["hard_sl"]:
                    pos = None
                    continue
                pos["peak"] = max(pos["peak"], b.high)
                trail = max(pos["peak"] - tr_m * atr[i], x_lo[i])
                pos["exit_trigger"] = round(trail, 5)
                if b.close < trail:
                    pos = None
            else:
                if b.high >= pos["hard_sl"]:
                    pos = None
                    continue
                pos["peak"] = min(pos["peak"], b.low)
                trail = min(pos["peak"] + tr_m * atr[i], x_hi[i])
                pos["exit_trigger"] = round(trail, 5)
                if b.close > trail:
                    pos = None
            continue

        sl_dist = max(atr[i], b.close * 0.001) * sl_m
        risk_usd = account_capital * (effective_risk_pct / 100.0)
        qty = risk_usd / max(sl_dist, 1e-9)
        if b.close > e_hi[i]:
            pos = {
                "leg": leg.label,
                "symbol": leg.symbol,
                "side": "LONG",
                "entry_date": datetime.fromtimestamp(b.time, tz=UTC).strftime("%Y-%m-%d"),
                "entry_price": round(b.close, 5),
                "last_price": round(recent_bars[-1].close, 5),
                "hard_sl": round(b.close - sl_dist, 5),
                "exit_trigger": round(max(b.high - tr_m * atr[i], x_lo[i]), 5),
                "peak": b.high,
                "qty": qty,
            }
        elif b.close < e_lo[i]:
            pos = {
                "leg": leg.label,
                "symbol": leg.symbol,
                "side": "SHORT",
                "entry_date": datetime.fromtimestamp(b.time, tz=UTC).strftime("%Y-%m-%d"),
                "entry_price": round(b.close, 5),
                "last_price": round(recent_bars[-1].close, 5),
                "hard_sl": round(b.close + sl_dist, 5),
                "exit_trigger": round(min(b.low + tr_m * atr[i], x_hi[i]), 5),
                "peak": b.low,
                "qty": qty,
            }

    if pos is not None:
        last_p = recent_bars[-1].close
        ep_val = pos["entry_price"]
        diff = (last_p - ep_val) if pos["side"] == "LONG" else (ep_val - last_p)
        pnl = diff * pos["qty"]
        if "JPY" in leg.symbol and pos["entry_price"] > 50.0:
            # BacktestEngine tính qty theo risk_usd / sl_dist nên diff * qty đã là USD chuẩn
            pass
        pos["unrealized_usd"] = round(pnl, 2)
        del pos["peak"]
        del pos["qty"]
    return pos


def run_live_paper_cycle(
    sync_network: bool = True,
    virtual_prop_capital: float = 50_000.0,
) -> dict[str, Any]:
    """Chạy 1 chu kỳ cập nhật Forward-Test Paper cục bộ và tính sổ sinh tồn ($110/tháng)."""
    assert_demo_only_guardrail(mode="LOCAL_PAPER", server_name="LOCAL_PAPER_DEMO")

    sync_map = refresh_latest_daily_bars() if sync_network else {"ALL": "LOCAL_CACHE"}

    # Tính hiệu quả 90 ngày gần nhất & vị thế đang mở thực tế trên tài khoản Demo $50,000
    now_ts = int(datetime.now(UTC).timestamp())
    cutoff_90d = now_ts - 90 * 86400
    realized_90d_usd = 0.0
    trades_90d = 0
    latest_prices: dict[str, dict[str, Any]] = {}

    bars_cache: dict[str, list[Bar]] = {}
    for sym, (_ticker, fname) in YAHOO_DAILY_MAP.items():
        path = RAW_DIR / fname
        if path.exists():
            b_list = load_bars_from_csv(path)
            bars_cache[sym] = b_list
            if b_list:
                last_b = b_list[-1]
                latest_prices[sym] = {
                    "close": last_b.close,
                    "date": datetime.fromtimestamp(last_b.time, tz=UTC).strftime("%Y-%m-%d"),
                    "sync": sync_map.get(sym, "LOCAL_CACHE"),
                }

    # Chạy 365 ngày gần nhất để lấy trạng thái Equity, Peak & RiskGuard chuẩn thực tế hiện tại
    closed_events: list[tuple[int, float, str]] = []
    for leg in SURVIVAL_PORTFOLIO_LEGS:
        b_list = bars_cache.get(leg.symbol, [])
        if len(b_list) < 260:
            continue
        window = b_list[-380:]
        cfg = build_backtest_config(leg.symbol)
        from dataclasses import replace

        cfg = replace(cfg, initial_capital=virtual_prop_capital, sizing_value=leg.risk_pct)
        res = run_single_backtest(
            window, leg.bot_cls(dict(leg.params)), symbol=leg.symbol, config=cfg
        )
        for tr in res.trades:
            if tr.exit_reason == "end_of_data":
                continue
            closed_events.append((tr.exit_time, tr.pnl_net, leg.label))
            if tr.exit_time >= cutoff_90d:
                realized_90d_usd += tr.pnl_net
                trades_90d += 1

    closed_events.sort(key=lambda x: x[0])
    eq = virtual_prop_capital
    pk = virtual_prop_capital
    for _ts, pnl, _lbl in closed_events:
        eq += pnl
        pk = max(pk, eq)

    risk_mult = compute_risk_multiplier(eq, pk, eq, RiskGuardConfig())

    open_positions: list[dict[str, Any]] = []
    for leg in SURVIVAL_PORTFOLIO_LEGS:
        b_list = bars_cache.get(leg.symbol, [])
        pos = _inspect_open_position_for_leg(b_list, leg, virtual_prop_capital, risk_mult)
        if pos is not None:
            open_positions.append(pos)

    open_unrealized_usd = round(sum(p["unrealized_usd"] for p in open_positions), 2)
    live_equity = round(eq + open_unrealized_usd, 2)
    live_peak = max(pk, live_equity)
    current_dd_pct = round((live_peak - live_equity) / live_peak * 100.0, 2)

    # Đọc thông số OOS 3 năm từ survival_study_report.json để đối chiếu chuẩn sinh tồn
    surv_file = REPORTS_DIR / "survival_study_report.json"
    oos_monthly_payout_50k = 203.38
    oos_survival_prob = 92.7
    if surv_file.exists():
        s_data = json.loads(surv_file.read_text(encoding="utf-8"))
        ex = s_data.get("oos_3y_1x_swapfree_exness", {})
        oos_monthly_payout_50k = float(
            ex.get("payout_projections_80pct_split", {}).get("acct_50k_usd_per_mo", 203.38)
        )
        oos_survival_prob = float(
            ex.get("monte_carlo_12m", {}).get("survival_prob_pct", 92.7)
        )

    avg_monthly_90d_payout = round((realized_90d_usd / 3.0) * PROP_PROFIT_SPLIT, 2)
    coverage_pct = round(oos_monthly_payout_50k / MONTHLY_SURVIVAL_BURN_USD * 100.0, 1)

    status = {
        "updated_at_utc": datetime.now(UTC).isoformat(),
        "execution_mode": "LOCAL_PAPER (DEMO ONLY)",
        "virtual_prop_capital_usd": virtual_prop_capital,
        "trail_1y_closed_equity_usd": round(eq, 2),
        "live_equity_usd": live_equity,
        "open_unrealized_usd": open_unrealized_usd,
        "current_drawdown_pct": current_dd_pct,
        "dd_cushion_to_10pct_limit": round(10.0 - current_dd_pct, 2),
        "risk_guard_multiplier": risk_mult,
        "realized_90d_usd": round(realized_90d_usd, 2),
        "trades_90d": trades_90d,
        "recent_90d_monthly_payout_80pct_usd": avg_monthly_90d_payout,
        "survival_ledger": {
            "monthly_burn_usd": MONTHLY_SURVIVAL_BURN_USD,
            "living_cost_usd": 100.0,
            "electricity_cost_usd": 10.0,
            "oos_expected_monthly_payout_50k_usd": oos_monthly_payout_50k,
            "survival_coverage_pct": coverage_pct,
            "mc_12m_survival_prob_pct": oos_survival_prob,
            "status": (
                "SELF_SUSTAINING"
                if oos_monthly_payout_50k >= MONTHLY_SURVIVAL_BURN_USD
                else "DEFICIT"
            ),
        },
        "latest_market_prices": latest_prices,
        "open_positions_count": len(open_positions),
        "open_positions": open_positions,
    }

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    LIVE_STATUS_JSON.write_text(json.dumps(status, indent=2), encoding="utf-8")
    with HEARTBEAT_LOG.open("a", encoding="utf-8") as f:
        f.write(
            json.dumps(
                {
                    "ts": status["updated_at_utc"],
                    "live_equity": live_equity,
                    "open_pos": len(open_positions),
                    "unrealized": open_unrealized_usd,
                    "dd_pct": current_dd_pct,
                }
            )
            + "\n"
        )
    return status


if __name__ == "__main__":
    st = run_live_paper_cycle(sync_network=True)
    sl = st["survival_ledger"]
    print(
        f"[LIVE PAPER DEMO] Equity=${st['live_equity_usd']:,.2f} | "
        f"OpenPos={st['open_positions_count']} (Unrealized=${st['open_unrealized_usd']:+,.2f}) | "
        f"DD={st['current_drawdown_pct']}% (Cushion={st['dd_cushion_to_10pct_limit']}%) | "
        f"RiskGuard={st['risk_guard_multiplier']}x"
    )
    print(
        f"[SURVIVAL LEDGER] Burn=${sl['monthly_burn_usd']}/mo | "
        f"OOS Payout($50k)=${sl['oos_expected_monthly_payout_50k_usd']}/mo "
        f"({sl['survival_coverage_pct']}% coverage) | "
        f"90d Live Payout Avg=${st['recent_90d_monthly_payout_80pct_usd']}/mo | "
        f"Status={sl['status']}"
    )
    for p in st["open_positions"]:
        print(
            f"  * {p['leg']:<11} {p['symbol']:<8} {p['side']:<5} | "
            f"Entry={p['entry_price']} ({p['entry_date']}) -> Last={p['last_price']} | "
            f"SL={p['hard_sl']} Trail/Exit={p['exit_trigger']} | PnL=${p['unrealized_usd']:+,.2f}"
        )
