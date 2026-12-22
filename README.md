# TradingBotLab — Multi-Strategy Bot Research & Minimal B/W Monitor

Kho nghiên cứu, backtest Walk-Forward (Train 70% / Purge / OOS 30%), định tuyến trạng thái thị trường (`RegimeRouterStrategy`) và **Web Bot Monitor tối giản trắng-đen** (tách riêng hoàn toàn khỏi web xem chart `TradingChart`).

## 1. Cấu trúc 7 module + Dashboard
- `core/`: Engine thuần Python (zero look-ahead `BarWindow`, `CostModel`, `worst_case SL/TP`, `PropFirmEvaluator`, `broker_safety` DEMO-ONLY).
- `datasets/`: Nạp CSV (MT5 Exness / TradingView) hoặc SQLite của `TradingChart`, chia Train/OOS theo trình tự thời gian.
- `features/`: `ADX`, `EMA Slope`, `Efficiency Ratio`, `ATR%`, `BB Bandwidth`, `Z-Score`, `Rolling Hurst`, `Donchian` (đã qua Causal Perturbation Test).
- `bots/`: 4 bot độc lập — `trend_pullback`, `range_mean_reversion`, `volatility_breakout`, `liquidity_sweep`.
- `regime/`: Phân loại 4 trạng thái (`TREND_UP`, `TREND_DOWN`, `RANGE`, `NO_TRADE`) + `hysteresis.py`.
- `router/`: `RegimeRouterStrategy` (không cắt ngang vị thế đang mở của bot cũ khi đổi pha).
- `evaluation/`: Walk-Forward + Scorecard + xuất báo cáo CSV vào `evaluation/reports/`.
- `dashboard/`: Giao diện **trắng-đen tối giản** (stdlib Python, 0 phụ thuộc ngoài).
- `connector/`: Xuất lệnh & markers ra JSON cho `TradingChart` khi cần xem trực quan trên chart.

## 2. Chạy nhanh

```bash
# Cài môi trường & chạy kiểm chứng toàn bộ (ruff + pytest + ranh giới pure Python)
uv sync
./scripts/verify.sh

# Chạy benchmark Walk-Forward (4 bot + Router) ra CSV
uv run python -m evaluation.walk_forward

# Mở Web Bot Monitor Dashboard trắng-đen tại http://127.0.0.1:8080
uv run python -m dashboard.server
```
