"""Chốt chặn an toàn 2 lớp: CẤM TUYỆT ĐỐI tài khoản tiền thật (DEMO ONLY)."""


class LiveAccountForbiddenError(RuntimeError):
    """Ném lỗi ngay lập tức nếu phát hiện tài khoản Real/Live."""


def assert_demo_only_guardrail(server_name: str, trade_mode: int) -> None:
    srv_l = server_name.strip().lower()
    if "real" in srv_l or "live" in srv_l:
        raise LiveAccountForbiddenError(f"Live server forbidden: {server_name}")
    if "demo" not in srv_l and "trial" not in srv_l:
        raise LiveAccountForbiddenError(f"Server must be Demo/Trial: {server_name}")
    if trade_mode != 0:
        msg = f"trade_mode={trade_mode} is NOT ACCOUNT_TRADE_MODE_DEMO (0)"
        raise LiveAccountForbiddenError(msg)
