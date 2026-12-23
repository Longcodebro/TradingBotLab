"""Nạp & chia tập dữ liệu OHLCV theo trình tự thời gian (chống rò rỉ tương lai)."""

import csv
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from core.models import Bar


@dataclass(frozen=True)
class TimeSplit:
    train: list[Bar]
    valid: list[Bar]
    test: list[Bar]


def load_bars_csv(path: str | Path) -> list[Bar]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Missing CSV: {p}")
    by_time: dict[int, Bar] = {}
    with p.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ts = int(float(row["time"]))
            o = float(row["open"])
            h = float(row["high"])
            l_val = float(row["low"])
            c = float(row["close"])
            v = float(row.get("volume", 0.0) or 0.0)
            if min(o, h, l_val, c) <= 0:
                continue
            by_time[ts] = Bar(
                time=ts,
                open=o,
                high=max(h, o, c),
                low=min(l_val, o, c),
                close=c,
                volume=v,
            )
    return [by_time[t] for t in sorted(by_time)]


def split_recent_holdout(
    bars: list[Bar],
    valid_days: int = 180,
    test_days: int = 30,
    purge_bars: int = 24,
) -> TimeSplit:
    """Tách Train -> Purge -> Valid -> Purge -> Recent Test (mặc định 30 ngày gần nhất)."""
    if not bars:
        return TimeSplit([], [], [])
    latest_dt = datetime.fromtimestamp(bars[-1].time, tz=UTC)
    test_start_ts = int((latest_dt - timedelta(days=test_days)).timestamp())
    valid_start_ts = int((latest_dt - timedelta(days=test_days + valid_days)).timestamp())

    raw_train = [b for b in bars if b.time < valid_start_ts]
    raw_valid = [b for b in bars if valid_start_ts <= b.time < test_start_ts]
    test = [b for b in bars if b.time >= test_start_ts]

    train = raw_train[:-purge_bars] if len(raw_train) > purge_bars else []
    valid = raw_valid[:-purge_bars] if len(raw_valid) > purge_bars else []
    return TimeSplit(train=train, valid=valid, test=test)
