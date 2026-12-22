"""Thực thi & đồng bộ lệnh Demo thật vào container Exness MT5 (Wine 11.10) — DEMO ONLY."""

import json
import subprocess
from typing import Any

from live.paper_daemon import LIVE_STATUS_JSON, LiveAccountForbiddenError

CONTAINER_NAME = "tradingchart-exness-mt5-demo"

# Map mã chuẩn TradingBotLab -> mã hợp đồng thực tế trên Exness MT5 Demo
EXNESS_SYMBOL_MAP: dict[str, str] = {
    "XAUUSDm": "XAUUSDm",
    "BTCUSDm": "BTCUSDm",
    "USOILm": "USOILm",
    "USDJPYm": "USDJPYm",
    "NAS100m": "USTECm",
}

MAGIC_NUMBER = 202612


def _run_in_mt5_wine(py_code: str, timeout: int = 25) -> dict[str, Any]:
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
    raw_lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    for ln in reversed(raw_lines):
        if ln.startswith("{") and ln.endswith("}"):
            return dict(json.loads(ln))
    msg = f"MT5 Wine call failed (rc={proc.returncode}): {proc.stdout[-300:]} {proc.stderr[-300:]}"
    raise RuntimeError(msg)


def fetch_mt5_demo_snapshot() -> dict[str, Any]:
    """Đọc trạng thái tài khoản & vị thế đang mở trên Exness Demo (kiểm tra khóa 2 lớp)."""
    code = """
import json, MetaTrader5 as mt5
if not mt5.initialize():
    print(json.dumps({"ok": False, "error": str(mt5.last_error())}))
else:
    info = mt5.account_info()
    if info is None:
        print(json.dumps({"ok": False, "error": "account_info is None"}))
    else:
        srv = str(info.server)
        srv_l = srv.lower()
        is_demo = (
            info.trade_mode == 0
            and ("trial" in srv_l or "demo" in srv_l)
            and ("real" not in srv_l and "live" not in srv_l)
        )
        pos_list = []
        if is_demo:
            for p in (mt5.positions_get() or []):
                pos_list.append({
                    "ticket": int(p.ticket),
                    "symbol": p.symbol,
                    "side": "LONG" if p.type == 0 else "SHORT",
                    "lots": float(p.volume),
                    "open_price": float(p.price_open),
                    "current_price": float(p.price_current),
                    "sl": float(p.sl),
                    "tp": float(p.tp),
                    "profit": round(float(p.profit), 2),
                    "magic": int(p.magic),
                    "comment": str(p.comment),
                })
        print(json.dumps({
            "ok": True,
            "is_demo": is_demo,
            "login": int(info.login),
            "server": srv,
            "trade_mode": int(info.trade_mode),
            "balance": float(info.balance),
            "equity": float(info.equity),
            "free_margin": float(info.margin_free),
            "currency": str(info.currency),
            "leverage": int(info.leverage),
            "positions": pos_list,
        }))
    mt5.shutdown()
"""
    snap = _run_in_mt5_wine(code)
    if not snap.get("ok"):
        raise RuntimeError(f"MT5 Demo snapshot error: {snap.get('error')}")
    if not snap.get("is_demo"):
        raise LiveAccountForbiddenError(
            f"LIVE_ACCOUNT_FORBIDDEN: server={snap.get('server')} "
            f"trade_mode={snap.get('trade_mode')}"
        )
    return snap


def sync_desired_positions_to_mt5_demo(
    risk_per_leg_pct: float = 0.50,
    max_lots_cap: float = 0.05,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Đồng bộ vị thế từ Live Paper Status sang Exness MT5 Demo (không mở trùng lệnh)."""
    if not LIVE_STATUS_JSON.exists():
        raise RuntimeError("Missing live_survival_status.json; run live.paper_daemon first.")

    live_state = json.loads(LIVE_STATUS_JSON.read_text(encoding="utf-8"))
    desired = live_state.get("open_positions", [])

    # Xác minh khóa 2 lớp DEMO ONLY trước khi tạo lệnh
    snap = fetch_mt5_demo_snapshot()
    existing_comments = {
        p["comment"] for p in snap.get("positions", []) if p.get("magic") == MAGIC_NUMBER
    }

    payload_items: list[dict[str, Any]] = []
    skipped: list[str] = []
    for pos in desired:
        ex_sym = EXNESS_SYMBOL_MAP.get(pos["symbol"])
        if not ex_sym:
            skipped.append(f"{pos['leg']}:no_symbol_map")
            continue
        comment = f"BL:{pos['leg']}"[:30]
        if comment in existing_comments:
            skipped.append(f"{pos['leg']}:already_open")
            continue
        # Chống đuổi giá: bỏ qua lệnh đã chạy quá xa điểm vào (> 5% so với entry gốc)
        ep = float(pos.get("entry_price", 0.0))
        lp = float(pos.get("last_price", 0.0))
        if ep > 0 and abs(lp - ep) / ep > 0.05:
            skipped.append(f"{pos['leg']}:stale_drift_{abs(lp - ep) / ep * 100:.1f}pct")
            continue
        payload_items.append(
            {
                "leg": pos["leg"],
                "symbol": ex_sym,
                "side": pos["side"],
                "hard_sl": float(pos["hard_sl"]),
                "comment": comment,
            }
        )

    if dry_run or not payload_items:
        return {
            "mode": "DRY_RUN" if dry_run else "NO_NEW_ORDERS",
            "account": {
                "login": snap["login"],
                "server": snap["server"],
                "balance": snap["balance"],
            },
            "planned": payload_items,
            "skipped": skipped,
            "executed": [],
        }

    items_json = json.dumps(payload_items)
    exec_code = f"""
import json, math, MetaTrader5 as mt5
items = json.loads({items_json!r})
out = []
if not mt5.initialize():
    print(json.dumps({{"ok": False, "error": str(mt5.last_error())}}))
else:
    info = mt5.account_info()
    srv_l = str(info.server).lower() if info else ""
    is_demo = (
        info is not None
        and info.trade_mode == 0
        and ("trial" in srv_l or "demo" in srv_l)
        and ("real" not in srv_l and "live" not in srv_l)
    )
    if not is_demo:
        print(json.dumps({{"ok": False, "error": "LIVE_ACCOUNT_FORBIDDEN"}}))
    else:
        bal = float(info.balance)
        risk_usd = bal * ({risk_per_leg_pct} / 100.0)
        for it in items:
            sym = it["symbol"]
            mt5.symbol_select(sym, True)
            s_info = mt5.symbol_info(sym)
            tick = mt5.symbol_info_tick(sym)
            if s_info is None or tick is None:
                out.append({{"leg": it["leg"], "symbol": sym, "status": "NO_QUOTE"}})
                continue
            is_buy = it["side"] == "LONG"
            price = float(tick.ask if is_buy else tick.bid)
            sl = float(it["hard_sl"])
            # Bỏ qua nếu giá hiện tại đã xuyên qua SL (chống lỗi Invalid stops)
            if (is_buy and sl >= price) or ((not is_buy) and sl <= price):
                out.append({{"leg": it["leg"], "symbol": sym, "status": "SL_PAST_PRICE"}})
                continue
            sl_dist = abs(price - sl)
            tv = float(s_info.trade_tick_value or 1.0)
            ts = float(s_info.trade_tick_size or s_info.point or 1e-5)
            loss_per_lot = (sl_dist / max(ts, 1e-9)) * tv
            raw_lots = risk_usd / max(loss_per_lot, 1e-6)
            step = float(s_info.volume_step or 0.01)
            vmin = float(s_info.volume_min or 0.01)
            vmax = min(float(s_info.volume_max or 1.0), float({max_lots_cap}))
            lots = max(vmin, min(vmax, math.floor(raw_lots / step) * step))
            lots = round(lots, 2)
            req = {{
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": sym,
                "volume": lots,
                "type": mt5.ORDER_TYPE_BUY if is_buy else mt5.ORDER_TYPE_SELL,
                "price": price,
                "sl": round(sl, int(s_info.digits)),
                "deviation": 30,
                "magic": {MAGIC_NUMBER},
                "comment": it["comment"],
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }}
            res = mt5.order_send(req)
            if res is not None and res.retcode == mt5.TRADE_RETCODE_DONE:
                out.append({{
                    "leg": it["leg"],
                    "symbol": sym,
                    "side": it["side"],
                    "lots": lots,
                    "ticket": int(res.order),
                    "price": float(res.price),
                    "status": "FILLED",
                }})
            else:
                # Fallback FOK nếu sàn yêu cầu filling FOK cho mã này
                req["type_filling"] = mt5.ORDER_FILLING_FOK
                res2 = mt5.order_send(req)
                if res2 is not None and res2.retcode == mt5.TRADE_RETCODE_DONE:
                    out.append({{
                        "leg": it["leg"],
                        "symbol": sym,
                        "side": it["side"],
                        "lots": lots,
                        "ticket": int(res2.order),
                        "price": float(res2.price),
                        "status": "FILLED",
                    }})
                else:
                    code = int(res2.retcode) if res2 else -1
                    cmt = str(res2.comment) if res2 else "None"
                    out.append({{
                        "leg": it["leg"],
                        "symbol": sym,
                        "lots": lots,
                        "status": f"ERR_{{code}}",
                        "detail": cmt,
                    }})
        print(json.dumps({{"ok": True, "executed": out}}))
    mt5.shutdown()
"""
    res = _run_in_mt5_wine(exec_code, timeout=45)
    if not res.get("ok"):
        raise RuntimeError(f"MT5 Demo order sync failed: {res.get('error')}")
    return {
        "mode": "EXNESS_MT5_DEMO_LIVE",
        "account": {"login": snap["login"], "server": snap["server"], "balance": snap["balance"]},
        "skipped": skipped,
        "executed": res.get("executed", []),
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Sync TradingBotLab signals to Exness MT5 Demo")
    parser.add_argument("--execute", action="store_true", help="Gửi lệnh Demo thật vào MT5")
    parser.add_argument("--risk-pct", type=float, default=0.50, help="% rủi ro mỗi lệnh")
    parser.add_argument("--max-lots", type=float, default=0.05, help="Trần lot an toàn mỗi lệnh")
    args = parser.parse_args()

    result = sync_desired_positions_to_mt5_demo(
        risk_per_leg_pct=args.risk_pct,
        max_lots_cap=args.max_lots,
        dry_run=not args.execute,
    )
    print(json.dumps(result, indent=2))
