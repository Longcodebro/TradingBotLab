"""Đồng bộ các chiến lược ĐÃ PASS sang Exness MT5 Demo (CÓ SL + TP + DỊCH CHUYỂN SL ĐỘNG)."""

import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.backtester import run_backtest
from core.broker_safety import assert_demo_only_guardrail
from core.indicators import compute_atr
from core.models import Bar
from datasets.loader import load_bars_csv
from evaluation.model_coordinator import compute_causal_feature_map, fit_logreg_l2, predict_proba
from evaluation.prop_eval import RAW_DIR, REPORT_PATH
from strategies.donchian_dynamic import DonchianDynamicStrategy
from strategies.squeeze_breakout_dynamic import SqueezeBreakoutDynamicStrategy
from strategies.trend_pullback_dynamic import TrendPullbackDynamicStrategy

CONTAINER_NAME = os.environ.get("MT5_CONTAINER_NAME", "tradingchart-exness-mt5-demo")
MAGIC_NUMBER = 202612
JOURNAL_PATH = Path(__file__).resolve().parent / "demo_journal.jsonl"


def _build_strategy(strat_key: str):
    if strat_key == "Donchian_20":
        return DonchianDynamicStrategy(entry_period=20)
    if strat_key == "Donchian_55":
        return DonchianDynamicStrategy(entry_period=55)
    if strat_key == "TrendPullback":
        return TrendPullbackDynamicStrategy()
    if strat_key == "SqueezeBreakout_24":
        return SqueezeBreakoutDynamicStrategy(lookback=24)
    raise ValueError(f"Unknown strategy: {strat_key}")


def _run_in_mt5_wine(py_code: str, timeout: int = 30) -> dict[str, Any]:
    cmd = [
        "docker",
        "exec",
        "-u",
        "abc",
        "-e",
        "WINEPREFIX=/config/.wine",
        CONTAINER_NAME,
        "wine",
        "python.exe",
        "-c",
        py_code,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    for ln in reversed(proc.stdout.splitlines()):
        s = ln.strip()
        if s.startswith("{") and s.endswith("}"):
            return dict(json.loads(s))
    raise RuntimeError(f"MT5 Wine failed (rc={proc.returncode}): {proc.stdout[-300:]}")


def compute_dynamic_sl_tp_update(
    pos: dict[str, Any],
    atr_val: float,
    be_trigger_r: float = 1.0,
    trail_atr_mult: float = 2.0,
    trail_start_r: float = 1.2,
) -> tuple[float | None, float | None]:
    """Tính SL/TP mới (Breakeven + Trailing SL) theo diễn biến giá hiện tại."""
    side = str(pos.get("side", ""))
    open_p = float(pos["open_price"])
    cur_p = float(pos["current_price"])
    cur_sl = float(pos.get("sl", 0.0))
    cur_tp = float(pos.get("tp", 0.0))
    if cur_sl <= 0 or atr_val <= 0:
        return None, None

    init_risk = abs(open_p - cur_sl)
    if init_risk <= 0:
        return None, None

    new_sl: float | None = None
    if side == "LONG":
        cur_r = (cur_p - open_p) / init_risk
        if cur_r >= be_trigger_r and cur_sl < open_p:
            new_sl = open_p
        if cur_r >= trail_start_r:
            cand = cur_p - trail_atr_mult * atr_val
            if cand > (new_sl if new_sl is not None else cur_sl) and cand < cur_p:
                new_sl = cand
    elif side == "SHORT":
        cur_r = (open_p - cur_p) / init_risk
        if cur_r >= be_trigger_r and cur_sl > open_p:
            new_sl = open_p
        if cur_r >= trail_start_r:
            cand = cur_p + trail_atr_mult * atr_val
            if cand < (new_sl if new_sl is not None else cur_sl) and cand > cur_p:
                new_sl = cand

    return new_sl, (cur_tp if cur_tp > 0 else None)


def evaluate_latest_passed_signals() -> list[dict[str, Any]]:
    """Chạy các nhánh PASS và chấm điểm xác suất ml_prob bằng Model Điều Phối causal."""
    if not REPORT_PATH.exists():
        raise RuntimeError("Missing evaluation/pass_report.json; run evaluation.prop_eval first.")
    rep = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    passed = rep.get("passed_legs", [])
    signals: list[dict[str, Any]] = []
    bars_cache: dict[str, list[Bar]] = {}
    feat_cache: dict[str, dict[int, list[float]]] = {}
    xs: list[list[float]] = []
    ys: list[int] = []

    for leg in passed:
        csv_name = leg["csv_name"]
        if csv_name not in bars_cache:
            b_list = load_bars_csv(RAW_DIR / csv_name)
            bars_cache[csv_name] = b_list
            feat_cache[csv_name] = compute_causal_feature_map(b_list)
        bars = bars_cache[csv_name]
        f_map = feat_cache[csv_name]
        if len(bars) < 220:
            continue
        res = run_backtest(bars, _build_strategy(leg["strategy"]), symbol=leg["symbol"])
        is_1d = 1.0 if leg["timeframe"] == "1d" else 0.0
        for tr in res.trades:
            fv = f_map.get(tr.entry_time)
            if fv is not None:
                xs.append([*fv, float(tr.side), is_1d])
                ys.append(1 if tr.pnl_net > 0 else 0)

    model = fit_logreg_l2(xs, ys, l2=2.0) if len(xs) >= 25 else None

    for leg in passed:
        csv_name = leg["csv_name"]
        bars = bars_cache[csv_name]
        f_map = feat_cache[csv_name]
        if len(bars) < 220:
            continue
        strat = _build_strategy(leg["strategy"])
        strat.prepare(bars)
        sig = strat.on_bar(len(bars) - 1, bars)
        atr = compute_atr(bars, 14)[-1]
        is_1d = 1.0 if leg["timeframe"] == "1d" else 0.0
        fv_last = f_map.get(bars[-1].time)
        ml_prob = (
            round(predict_proba([*fv_last, float(sig.side), is_1d], model), 4)
            if (sig is not None and model is not None and fv_last is not None)
            else None
        )
        signals.append(
            {
                "leg_id": f"{leg['symbol']}_{leg['timeframe']}_{leg['strategy']}",
                "symbol": leg["symbol"],
                "timeframe": leg["timeframe"],
                "strategy": leg["strategy"],
                "last_close": bars[-1].close,
                "atr": atr,
                "signal": (
                    {
                        "side": "LONG" if sig.side == 1 else "SHORT",
                        "sl_dist": sig.sl_dist,
                        "tp_dist": sig.tp_dist,
                        "ml_prob": ml_prob,
                    }
                    if sig is not None
                    else None
                ),
            }
        )
    return signals


def sync_to_exness_demo(
    risk_pct: float = 0.35, max_lots: float = 0.05, dry_run: bool = True
) -> dict[str, Any]:
    """Đồng bộ tín hiệu PASS lên Exness MT5 Demo (bắt buộc SL + TP + dịch chuyển SL động)."""
    signals = evaluate_latest_passed_signals()
    snap = _run_in_mt5_wine(
        """
import json, MetaTrader5 as mt5
if not mt5.initialize():
    print(json.dumps({"ok": False, "error": str(mt5.last_error())}))
else:
    info = mt5.account_info()
    pos = [{
        "ticket": int(p.ticket), "symbol": p.symbol,
        "side": "LONG" if p.type == 0 else "SHORT",
        "lots": float(p.volume), "open_price": float(p.price_open),
        "current_price": float(p.price_current),
        "sl": float(p.sl), "tp": float(p.tp),
        "magic": int(p.magic), "comment": str(p.comment),
    } for p in (mt5.positions_get() or [])]
    print(json.dumps({
        "ok": True, "server": str(info.server), "trade_mode": int(info.trade_mode),
        "login": int(info.login), "balance": float(info.balance), "equity": float(info.equity),
        "positions": pos,
    }))
    mt5.shutdown()
"""
    )
    if not snap.get("ok"):
        raise RuntimeError(f"MT5 error: {snap.get('error')}")
    assert_demo_only_guardrail(str(snap["server"]), int(snap["trade_mode"]))

    open_comments = {p["comment"] for p in snap["positions"] if p["magic"] == MAGIC_NUMBER}
    atr_by_symbol = {s["symbol"]: s["atr"] for s in signals}

    sl_updates: list[dict[str, Any]] = []
    for p in snap["positions"]:
        if p["magic"] != MAGIC_NUMBER:
            continue
        atr_val = float(atr_by_symbol.get(p["symbol"], 0.0))
        new_sl, cur_tp = compute_dynamic_sl_tp_update(p, atr_val)
        if new_sl is not None:
            sl_updates.append(
                {
                    "ticket": p["ticket"],
                    "symbol": p["symbol"],
                    "new_sl": new_sl,
                    "tp": cur_tp or 0.0,
                }
            )

    new_orders: list[dict[str, Any]] = []
    for s in signals:
        if s["signal"] is None:
            continue
        cmt = f"V2:{s['leg_id']}"[:30]
        if cmt in open_comments:
            continue
        new_orders.append(
            {
                "symbol": s["symbol"],
                "side": s["signal"]["side"],
                "sl_dist": s["signal"]["sl_dist"],
                "tp_dist": s["signal"]["tp_dist"],
                "comment": cmt,
            }
        )

    if dry_run or (not new_orders and not sl_updates):
        return {
            "mode": "DRY_RUN" if dry_run else "NO_CHANGES",
            "account": {
                "login": snap["login"],
                "server": snap["server"],
                "balance": snap["balance"],
            },
            "planned_orders": new_orders,
            "planned_sl_updates": sl_updates,
        }

    # Thực thi mở lệnh mới (kèm SL + TP) và dịch chuyển SL động trên Exness Demo
    payload = json.dumps({"orders": new_orders, "sl_updates": sl_updates})
    res = _run_in_mt5_wine(
        f"""
import json, math, MetaTrader5 as mt5
p = json.loads({payload!r})
mt5.initialize()
info = mt5.account_info()
srv_l = str(info.server).lower()
is_demo = (
    info.trade_mode == 0
    and ("demo" in srv_l or "trial" in srv_l)
    and ("real" not in srv_l and "live" not in srv_l)
)
if not is_demo:
    print(json.dumps({{"ok": False, "error": "LIVE_ACCOUNT_FORBIDDEN"}}))
else:
    executed, modified = [], []
    risk_usd = float(info.balance) * ({risk_pct} / 100.0)
    for o in p["orders"]:
        sym = o["symbol"]
        mt5.symbol_select(sym, True)
        si = mt5.symbol_info(sym)
        tk = mt5.symbol_info_tick(sym)
        if not si or not tk:
            continue
        is_buy = o["side"] == "LONG"
        price = float(tk.ask if is_buy else tk.bid)
        sl = round(price - o["sl_dist"] if is_buy else price + o["sl_dist"], int(si.digits))
        tp = round(price + o["tp_dist"] if is_buy else price - o["tp_dist"], int(si.digits))
        tv = float(si.trade_tick_value or 1.0)
        ts = float(si.trade_tick_size or si.point or 1e-5)
        raw_lots = round(risk_usd / max((o["sl_dist"] / ts) * tv, 1e-6), 2)
        lots = max(float(si.volume_min), min(float({max_lots}), raw_lots))
        r = mt5.order_send({{
            "action": mt5.TRADE_ACTION_DEAL, "symbol": sym, "volume": lots,
            "type": mt5.ORDER_TYPE_BUY if is_buy else mt5.ORDER_TYPE_SELL, "price": price,
            "sl": sl, "tp": tp, "deviation": 30, "magic": {MAGIC_NUMBER}, "comment": o["comment"],
            "type_time": mt5.ORDER_TIME_GTC, "type_filling": mt5.ORDER_FILLING_IOC,
        }})
        rc = int(r.retcode) if r else -1
        executed.append({{"symbol": sym, "side": o["side"], "lots": lots,
            "sl": sl, "tp": tp, "retcode": rc}})
    for su in p["sl_updates"]:
        si = mt5.symbol_info(su["symbol"])
        if si:
            new_sl = round(su["new_sl"], int(si.digits))
            tp_val = round(su["tp"], int(si.digits))
            r = mt5.order_send({{
                "action": mt5.TRADE_ACTION_SLTP, "position": int(su["ticket"]),
                "symbol": su["symbol"], "sl": new_sl, "tp": tp_val,
            }})
            rc = int(r.retcode) if r else -1
            modified.append({{"ticket": su["ticket"], "new_sl": new_sl, "retcode": rc}})
    print(json.dumps({{"ok": True, "executed": executed, "modified": modified}}))
mt5.shutdown()
"""
    )
    JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with JOURNAL_PATH.open("a", encoding="utf-8") as jf:
        jf.write(json.dumps({"ts": datetime.now(UTC).isoformat(), "res": res}) + "\n")
    return res
