from collections.abc import Sequence

from regime.labels import RegimeState


def apply_hysteresis(
    raw_states: Sequence[RegimeState],
    min_confirm_bars: int = 3,
) -> list[RegimeState]:
    """
    Chỉ chuyển sang trạng thái mới nếu trạng thái đó xuất hiện liên tiếp >= `min_confirm_bars` nến.
    Giúp chống nhiễu chuyển pha (whipsaw) khi thị trường ở vùng giao thoa.
    """
    if min_confirm_bars <= 1:
        return list(raw_states)
    if not raw_states:
        return []

    confirmed: list[RegimeState] = []
    current = raw_states[0]
    candidate: RegimeState | None = None
    streak = 0

    for st in raw_states:
        if st == current:
            candidate = None
            streak = 0
            confirmed.append(current)
            continue

        if st == candidate:
            streak += 1
        else:
            candidate = st
            streak = 1

        if streak >= min_confirm_bars:
            current = st
            candidate = None
            streak = 0
        confirmed.append(current)

    return confirmed
