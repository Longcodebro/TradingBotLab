#!/usr/bin/env bash
# Script kiểm chứng tự động cho TradingBotLab
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATUS=0

echo "=== [Harness Verify] TradingBotLab ==="

# 1. Kiểm tra bất biến pure Python ở core/ và features/
for layer in core features; do
  if grep -rnE "^\s*(import|from)\s+(fastapi|pydantic|sqlite3|httpx|websockets|psycopg|uvicorn)" "$ROOT_DIR/$layer" >/dev/null 2>&1; then
    echo "[FAIL] Vi phạm bất biến: $layer/ đang import thư viện framework hoặc I/O!"
    grep -rnE "^\s*(import|from)\s+(fastapi|pydantic|sqlite3|httpx|websockets|psycopg|uvicorn)" "$ROOT_DIR/$layer"
    STATUS=1
  else
    echo "[OK] $layer/ sạch phụ thuộc framework/I/O."
  fi
done

# 2. Chạy ruff & pytest
pushd "$ROOT_DIR" >/dev/null
if command -v uv >/dev/null 2>&1; then
  uv run ruff check . || STATUS=1
  uv run pytest -q || STATUS=1
else
  python3 -m pytest -q || STATUS=1
fi
popd >/dev/null

if [[ $STATUS -ne 0 ]]; then
  echo "=== [FAIL] Verification thất bại ==="
  exit $STATUS
fi

echo "=== [PASS] Toàn bộ kiểm tra TradingBotLab đạt yêu cầu ==="
