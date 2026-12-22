import math

ACCOUNT_TRADE_MODE_DEMO = 0


class LiveAccountForbiddenError(PermissionError):
    """Ném ra ngay lập tức khi phát hiện tài khoản Real/Live hoặc không phải DEMO."""


def validate_demo_account(server: str, trade_mode: int | str) -> None:
    """Khóa cứng 2 lớp theo AGENTS.md: server phải là Trial/Demo và trade_mode == DEMO."""
    srv = server.strip().lower()
    if not srv:
        raise LiveAccountForbiddenError("Empty broker server name is forbidden")
    if "real" in srv or "live" in srv:
        raise LiveAccountForbiddenError(f"Live/Real server '{server}' is strictly forbidden!")
    if "trial" not in srv and "demo" not in srv:
        raise LiveAccountForbiddenError(
            f"Server '{server}' must explicitly contain 'Trial' or 'Demo'"
        )

    is_demo_mode = (trade_mode == ACCOUNT_TRADE_MODE_DEMO) or (
        isinstance(trade_mode, str) and trade_mode.strip().upper() == "DEMO"
    )
    if not is_demo_mode:
        raise LiveAccountForbiddenError(
            f"Account trade_mode={trade_mode} is not ACCOUNT_TRADE_MODE_DEMO (0)!"
        )


def calculate_lots_from_risk(
    equity: float,
    risk_pct: float,
    entry_price: float,
    sl_price: float | None,
    contract_size: float = 100.0,
    min_lot: float = 0.01,
    max_lot: float = 50.0,
    lot_step: float = 0.01,
) -> float:
    if sl_price is None or abs(entry_price - sl_price) <= 1e-9 or equity <= 0 or risk_pct <= 0:
        return min_lot
    risk_usd = equity * (risk_pct / 100.0)
    loss_per_lot = abs(entry_price - sl_price) * contract_size
    if loss_per_lot <= 1e-9:
        return min_lot
    raw_lots = risk_usd / loss_per_lot
    stepped = math.floor(raw_lots / lot_step) * lot_step
    return round(min(max(stepped, min_lot), max_lot), 2)
