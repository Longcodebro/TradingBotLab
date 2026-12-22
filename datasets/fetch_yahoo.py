"""Tải dữ liệu lịch sử miễn phí (OHLCV) từ Yahoo Finance public chart API về datasets/raw/."""

import argparse
import csv
import json
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

RAW_DIR = Path(__file__).resolve().parent / "raw"


def fetch_yahoo_ohlcv(
    ticker: str = "EURUSD=X",
    interval: str = "1h",
    range_str: str = "730d",
    out_name: str | None = None,
) -> Path:
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
        f"?interval={interval}&range={range_str}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    result = payload["chart"]["result"][0]
    timestamps = result.get("timestamp", [])
    quote = result["indicators"]["quote"][0]
    opens = quote.get("open", [])
    highs = quote.get("high", [])
    lows = quote.get("low", [])
    closes = quote.get("close", [])
    volumes = quote.get("volume", [])

    clean_sym = ticker.replace("=X", "").replace("-", "").upper()
    filename = out_name or f"{clean_sym}_{interval}_yahoo.csv"
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RAW_DIR / filename

    rows_written = 0
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["time", "open", "high", "low", "close", "volume"])
        for i, ts in enumerate(timestamps):
            o, h, l, c = opens[i], highs[i], lows[i], closes[i]  # noqa: E741
            if None in (o, h, l, c):
                continue
            v = volumes[i] if i < len(volumes) and volumes[i] is not None else 0
            # Đảm bảo tính hợp lệ OHLC phòng trường hợp Yahoo trả glitch nhỏ
            hi = max(float(h), float(o), float(c))
            lo = min(float(l), float(o), float(c))
            writer.writerow([int(ts), f"{o:.5f}", f"{hi:.5f}", f"{lo:.5f}", f"{c:.5f}", float(v)])
            rows_written += 1

    if rows_written == 0:
        raise RuntimeError(f"No valid candles fetched for {ticker}")

    first_dt = datetime.fromtimestamp(int(timestamps[0]), tz=UTC).strftime("%Y-%m-%d")
    last_dt = datetime.fromtimestamp(int(timestamps[-1]), tz=UTC).strftime("%Y-%m-%d")
    print(f"Saved {rows_written} bars ({first_dt} -> {last_dt}) to {out_path}")
    return out_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch free historical OHLCV from Yahoo Finance")
    parser.add_argument("--ticker", type=str, default="EURUSD=X")
    parser.add_argument("--interval", type=str, default="1h")
    parser.add_argument("--range", dest="range_str", type=str, default="730d")
    args = parser.parse_args()
    fetch_yahoo_ohlcv(args.ticker, args.interval, args.range_str)
