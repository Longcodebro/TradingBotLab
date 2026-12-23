#!/usr/bin/env bash
set -euo pipefail

# Chu kỳ chạy tự động hàng ngày (treo máy / cron VPS):
# 1) Cập nhật nến 1d mới nhất
# 2) Chạy đánh giá lọc nhánh PASS (Train -> MCPT -> Valid -> Test 30d)
# 3) Đồng bộ lệnh có SL+TP & dịch chuyển SL động sang Exness MT5 Demo

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "=== [1/3] Refreshing latest 1d market bars ==="
uv run python datasets/fetch_yahoo.py --ticker GC=F --interval 1d --range 10y
mv -f datasets/raw/GC=F_1d_yahoo.csv datasets/raw/XAUUSD_1d_yahoo.csv 2>/dev/null || true
uv run python datasets/fetch_yahoo.py --ticker BTC-USD --interval 1d --range 10y
uv run python datasets/fetch_yahoo.py --ticker ETH-USD --interval 1d --range 10y

echo "=== [2/3] Running evaluation & model coordinator ==="
uv run python -m evaluation.prop_eval
uv run python -m evaluation.model_coordinator

echo "=== [3/3] Syncing PASS signals & dynamic SL/TP to Exness MT5 Demo ==="
uv run python -c "import json; from live.demo_sync import sync_to_exness_demo; print(json.dumps(sync_to_exness_demo(dry_run=False), indent=2))"
