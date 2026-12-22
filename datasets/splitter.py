from collections.abc import Sequence
from dataclasses import dataclass

from core.models import Bar


@dataclass(frozen=True, slots=True)
class DatasetSplit:
    train: list[Bar]
    oos: list[Bar]
    split_time: int
    purge_bars: int


def split_chronological(
    bars: Sequence[Bar],
    train_ratio: float = 0.7,
    purge_bars: int = 50,
) -> DatasetSplit:
    """Chia Train / Out-of-Sample theo đúng trình tự thời gian, cấm shuffle."""
    if not 0.1 <= train_ratio <= 0.9:
        raise ValueError(f"train_ratio must be in [0.1, 0.9], got {train_ratio}")
    if purge_bars < 0:
        raise ValueError("purge_bars must be >= 0")

    sorted_bars = sorted(bars, key=lambda b: b.time)
    n = len(sorted_bars)
    split_idx = int(n * train_ratio)
    oos_start = split_idx + purge_bars

    if split_idx < 10 or oos_start >= n - 10:
        raise ValueError(
            f"Not enough bars ({n}) for train_ratio={train_ratio} and purge_bars={purge_bars}"
        )

    train = sorted_bars[:split_idx]
    oos = sorted_bars[oos_start:]
    return DatasetSplit(
        train=train,
        oos=oos,
        split_time=oos[0].time,
        purge_bars=purge_bars,
    )
