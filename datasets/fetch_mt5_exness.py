"""Xuất dữ liệu lịch sử OHLCV từ container Exness MT5 (read-only) ra CSV vào datasets/raw/."""

import argparse
import base64
import gzip
import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

RAW_DIR = Path(__file__).resolve().parent / "raw"
CONTAINER_NAME = os.environ.get("MT5_CONTAINER_NAME", "tradingchart-exness-mt5-demo")

TIMEFRAME_MAP: dict[str, tuple[str, int]] = {
    "15m": ("TIMEFRAME_M15", 260_000),
    "1h": ("TIMEFRAME_H1", 70_000),
    "4h": ("TIMEFRAME_H4", 20_000),
    "1d": ("TIMEFRAME_D1", 4_000),
}


def fetch_mt5_history_to_csv(
    symbol: str = "EURUSDm",
    timeframe: str = "1h",
    years: int = 10,
) -> Path:
    tf_attr, max_bars = TIMEFRAME_MAP[timeframe]
    cutoff_ts = int((datetime.now(UTC) - timedelta(days=365 * years + 5)).timestamp())

    wine_code = f"""
import base64, gzip, io, csv, time, MetaTrader5 as mt5
if not mt5.initialize():
    raise RuntimeError(f"mt5.initialize failed: {{mt5.last_error()}}")
try:
    mt5.symbol_select({symbol!r}, True)
    time.sleep(1.0)
    tf = getattr(mt5, {tf_attr!r})
    chunks = []
    pos = 0
    chunk_size = 50000
    while pos < {max_bars}:
        r = mt5.copy_rates_from_pos({symbol!r}, tf, pos, min(chunk_size, {max_bars} - pos))
        if r is None or len(r) == 0:
            break
        chunks.append(r)
        if int(r[0]["time"]) <= {cutoff_ts} or len(r) < chunk_size:
            break
        pos += len(r)
    if not chunks:
        raise RuntimeError(f"No rates returned for {symbol} {timeframe}: {{mt5.last_error()}}")
    seen = {{}}
    for ch in chunks:
        for r in ch:
            t = int(r["time"])
            if t >= {cutoff_ts}:
                row = (
                    float(r["open"]),
                    float(r["high"]),
                    float(r["low"]),
                    float(r["close"]),
                    float(r["tick_volume"]),
                )
                seen[t] = row
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["time", "open", "high", "low", "close", "volume"])
    for t in sorted(seen):
        o, h, l_val, c, v = seen[t]
        w.writerow([t, o, h, l_val, c, v])
    gz = gzip.compress(buf.getvalue().encode("utf-8"))
    print("B64_START:" + base64.b64encode(gz).decode("ascii"))
finally:
    mt5.shutdown()
"""
    cmd = [
        "docker",
        "exec",
        "-u",
        "abc",
        "-e",
        "WINEPREFIX=/config/.wine",
        CONTAINER_NAME,
        "wine",
        "python.exe",
        "-c",
        wine_code,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    b64_line = next(
        (
            ln.split("B64_START:", 1)[1].strip()
            for ln in proc.stdout.splitlines()
            if "B64_START:" in ln
        ),
        None,
    )
    if not b64_line:
        raise RuntimeError(
            f"MT5 export failed for {symbol} {timeframe} (rc={proc.returncode}): "
            f"{proc.stdout[-300:]} {proc.stderr[-300:]}"
        )

    csv_bytes = gzip.decompress(base64.b64decode(b64_line))
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RAW_DIR / f"{symbol}_{timeframe}_exness.csv"
    out_path.write_bytes(csv_bytes)

    lines = csv_bytes.decode("utf-8").splitlines()
    first_ts = int(lines[1].split(",")[0])
    last_ts = int(lines[-1].split(",")[0])
    first_dt = datetime.fromtimestamp(first_ts, tz=UTC).strftime("%Y-%m-%d")
    last_dt = datetime.fromtimestamp(last_ts, tz=UTC).strftime("%Y-%m-%d")
    print(f"Saved {len(lines) - 1} bars ({first_dt} -> {last_dt}) to {out_path}")
    return out_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export historical OHLCV from Exness MT5 Docker")
    parser.add_argument("--symbol", type=str, default="EURUSDm")
    parser.add_argument("--years", type=int, default=10)
    parser.add_argument(
        "--timeframes",
        nargs="+",
        default=["15m", "1h", "4h", "1d"],
        choices=list(TIMEFRAME_MAP.keys()),
    )
    args = parser.parse_args()
    for tf in args.timeframes:
        fetch_mt5_history_to_csv(args.symbol, tf, args.years)
