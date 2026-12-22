from collections.abc import Sequence

from core.models import Bar


class BarWindow:
    """View chỉ đọc chặn tuyệt đối chiến lược truy cập nến có chỉ số > end_idx."""

    __slots__ = ("_bars", "_end_idx")

    def __init__(self, bars: Sequence[Bar], end_idx: int) -> None:
        if end_idx < 0 or end_idx >= len(bars):
            raise IndexError(f"Invalid end_idx={end_idx} for len={len(bars)}")
        self._bars = bars
        self._end_idx = end_idx

    def __len__(self) -> int:
        return self._end_idx + 1

    def __getitem__(self, idx: int) -> Bar:
        length = self._end_idx + 1
        actual = length + idx if idx < 0 else idx
        if actual < 0 or actual > self._end_idx:
            raise IndexError(f"Look-ahead forbidden: requested index {idx} at bar {self._end_idx}")
        return self._bars[actual]

    def to_list(self) -> list[Bar]:
        return [self._bars[i] for i in range(self._end_idx + 1)]
