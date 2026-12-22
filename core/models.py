from dataclasses import dataclass
from enum import StrEnum


class Timeframe(StrEnum):
    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"

    @property
    def seconds(self) -> int:
        mapping = {
            Timeframe.M1: 60,
            Timeframe.M5: 300,
            Timeframe.M15: 900,
            Timeframe.H1: 3600,
            Timeframe.H4: 14400,
            Timeframe.D1: 86400,
        }
        return mapping[self]

    @classmethod
    def from_str(cls, raw: str) -> "Timeframe":
        normalized = raw.strip().lower()
        for item in cls:
            if item.value == normalized:
                return item
        raise ValueError(f"Unsupported timeframe: {raw}")


@dataclass(frozen=True, slots=True)
class Bar:
    """Một cây nến OHLCV chuẩn UTC seconds, bất biến để tránh strategy ghi đè."""

    time: int
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    def __post_init__(self) -> None:
        if self.high < self.low:
            raise ValueError(f"Invalid bar at {self.time}: high ({self.high}) < low ({self.low})")

    @property
    def is_bullish(self) -> bool:
        return self.close >= self.open


@dataclass(frozen=True, slots=True)
class Dataset:
    symbol: str
    source: str
    market_type: str
    price_precision: int
    created_at: int
    description: str = ""
