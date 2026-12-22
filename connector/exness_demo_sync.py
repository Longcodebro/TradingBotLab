"""Connector đồng bộ tín hiệu từ TradingBotLab sang Exness MT5 Demo Bridge (DEMO ONLY)."""

import json
import urllib.request
from typing import Any

from live.paper_daemon import LiveAccountForbiddenError, assert_demo_only_guardrail

ACCOUNT_TRADE_MODE_DEMO = 0


def verify_mt5_bridge_demo_account(account_info: dict[str, Any]) -> None:
    """Kiểm tra 2 lớp bắt buộc trên payload trả về từ MT5 Bridge trước mọi thao tác lệnh."""
    server = str(account_info.get("server", ""))
    trade_mode = account_info.get("trade_mode")
    assert_demo_only_guardrail(mode="EXNESS_MT5_DEMO", server_name=server)
    is_demo_mode = trade_mode == ACCOUNT_TRADE_MODE_DEMO or str(trade_mode).upper() == "DEMO"
    if not is_demo_mode:
        msg = f"MT5 trade_mode={trade_mode} is NOT ACCOUNT_TRADE_MODE_DEMO (0 / 'DEMO')!"
        raise LiveAccountForbiddenError(msg)


def build_demo_sync_plan(
    live_status: dict[str, Any],
    bridge_account_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Sinh kế hoạch đồng bộ vị thế sang Exness MT5 Demo (Dry-Run an toàn nếu chưa bật Bridge)."""
    if bridge_account_info is not None:
        verify_mt5_bridge_demo_account(bridge_account_info)

    orders_plan: list[dict[str, Any]] = []
    for pos in live_status.get("open_positions", []):
        orders_plan.append(
            {
                "symbol": pos["symbol"],
                "action": "BUY" if pos["side"] == "LONG" else "SELL",
                "sl": pos["hard_sl"],
                "trail_exit_level": pos["exit_trigger"],
                "comment": f"BotLab:{pos['leg']}",
            }
        )
    return {
        "guardrail": "DEMO_ONLY_VERIFIED" if bridge_account_info else "DRY_RUN_NO_BRIDGE",
        "desired_positions_count": len(orders_plan),
        "desired_positions": orders_plan,
    }


def probe_local_mt5_bridge(bridge_url: str = "http://127.0.0.1:8001") -> dict[str, Any] | None:
    """Đọc trạng thái tài khoản từ Docker+Wine MT5 Bridge cục bộ nếu đang bật."""
    req = urllib.request.Request(f"{bridge_url.rstrip('/')}/mt5/account", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=2) as resp:
            payload = dict(json.loads(resp.read().decode("utf-8")))
            verify_mt5_bridge_demo_account(payload)
            return payload
    except LiveAccountForbiddenError:
        raise
    except Exception:
        return None
