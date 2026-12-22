import csv
import io
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from core.models import Bar


def _normalize_col(name: str) -> str:
    return name.strip().strip("<>").lower()


def _parse_timestamp(raw_date: str, raw_time: str | None = None) -> int:
    combined = f"{raw_date.strip()} {raw_time.strip()}" if raw_time else raw_date.strip()
    try:
        num = float(combined)
        ts = int(num)
        return ts // 1000 if ts > 10_000_000_000 else ts
    except ValueError:
        pass

    normalized = combined.replace(".", "-")
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(normalized, fmt).replace(tzinfo=UTC)
            return int(dt.timestamp())
        except ValueError:
            continue

    dt_iso = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    if dt_iso.tzinfo is None:
        dt_iso = dt_iso.replace(tzinfo=UTC)
    return int(dt_iso.timestamp())


def load_bars_from_csv(path: str | Path) -> list[Bar]:
    """Nạp nến từ CSV (hỗ trợ cả MT5 Exness tab-separated, TradingView, và Generic OHLCV)."""
    raw = Path(path).read_bytes()
    text = raw.decode("utf-8-sig").strip()
    if not text:
        raise ValueError(f"CSV file is empty: {path}")

    first_line = text.splitlines()[0]
    delimiter = "\t" if "\t" in first_line else (";" if ";" in first_line else ",")
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    if len(rows) < 2:
        raise ValueError("CSV must contain header and at least one bar row")

    headers = [_normalize_col(h) for h in rows[0]]
    col_idx = {h: idx for idx, h in enumerate(headers)}

    if "date" in col_idx and "time" in col_idx:
        date_idx = col_idx["date"]
        separate_time_idx = col_idx["time"]
    else:
        date_idx = next(
            (col_idx[k] for k in ("time", "timestamp", "datetime", "date") if k in col_idx),
            None,
        )
        separate_time_idx = None
    if date_idx is None:
        raise ValueError(f"Cannot detect timestamp column in headers: {rows[0]}")

    for req in ("open", "high", "low", "close"):
        if req not in col_idx:
            raise ValueError(f"Missing required column '{req}'")

    vol_idx = next((col_idx[k] for k in ("volume", "vol") if k in col_idx), None)
    tickvol_idx = next((col_idx[k] for k in ("tickvol", "tick_volume") if k in col_idx), None)

    by_time: dict[int, Bar] = {}
    for row in rows[1:]:
        if not row or len(row) <= max(col_idx["open"], col_idx["close"]):
            continue
        raw_t = row[separate_time_idx] if separate_time_idx is not None else None
        ts = _parse_timestamp(row[date_idx], raw_t)
        vol = float(row[vol_idx]) if (vol_idx is not None and row[vol_idx].strip()) else 0.0
        # MT5 Forex xuất <VOL>=0 và lưu khối lượng thực ở <TICKVOL>
        if vol == 0.0 and tickvol_idx is not None and row[tickvol_idx].strip():
            vol = float(row[tickvol_idx])
        by_time[ts] = Bar(
            time=ts,
            open=float(row[col_idx["open"]]),
            high=float(row[col_idx["high"]]),
            low=float(row[col_idx["low"]]),
            close=float(row[col_idx["close"]]),
            volume=vol,
        )

    if not by_time:
        raise ValueError("No valid candle rows parsed from CSV")
    return [by_time[t] for t in sorted(by_time.keys())]


def load_bars_from_sqlite(
    db_path: str | Path,
    symbol: str,
    source: str,
    timeframe: str,
) -> list[Bar]:
    """Đọc trực tiếp nến từ SQLite cục bộ của TradingChart (chế độ chỉ đọc)."""
    path = Path(db_path)
    if not path.exists():
        raise FileNotFoundError(f"SQLite DB not found: {path}")

    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            """
            SELECT time, open, high, low, close, volume
            FROM candles
            WHERE symbol = ? AND source = ? AND timeframe = ?
            ORDER BY time ASC;
            """,
            (symbol.upper(), source.lower(), timeframe.lower()),
        ).fetchall()
    finally:
        conn.close()

    return [
        Bar(
            time=int(r[0]),
            open=float(r[1]),
            high=float(r[2]),
            low=float(r[3]),
            close=float(r[4]),
            volume=float(r[5]),
        )
        for r in rows
    ]
