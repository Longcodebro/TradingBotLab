from enum import StrEnum


class RegimeState(StrEnum):
    TREND_UP = "TREND_UP"
    TREND_DOWN = "TREND_DOWN"
    RANGE = "RANGE"
    NO_TRADE = "NO_TRADE"
