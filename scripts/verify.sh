#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "=== [Verify] v2-scratch ==="
uv run ruff check core datasets strategies evaluation live tests
uv run pytest -q
echo "=== [PASS] All checks passed ==="
