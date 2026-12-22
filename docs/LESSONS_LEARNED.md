# Lessons Learned & Empirical Findings (TradingBotLab)

Tài liệu ghi nhớ ngắn gọn các phát hiện thực nghiệm và lỗi đã xử lý (chỉ số thật, không giả định).

## 1. Chiến lược & Tài sản
- **EURUSD 1h & Daily không có lợi thế bền vững:**
  - `1h` đảo chế độ gắt giữa Train (`2024–đầu 2026`, có sóng) và OOS (`giữa–cuối 2026`, sideway quét 2 đầu) → cả 5 bot + `regime_router` đều **FAIL OOS**.
  - `10Y Daily` (`2016–2023`): Turtle `20/10` (`+0.35%`, PF `1.03`), Turtle `55/20` (`-3.10%`, PF `0.68`), Connors `RSI(2)` (`-1.85%`, PF `0.52`).
- **Không khóa cứng R:R trên sóng lớn:**
  - Khóa TP `2.0R–2.5R` trên H1 chặt đứt đuôi lãi trong khi vẫn ăn đủ lỗ.
  - Bỏ TP cố định + dùng **Chandelier Trailing Stop (`2.5–3.0 ATR`) / Donchian Exit (`10`/`20`)** giúp `CTA Trailing Trend` thắng **6/6** cửa sổ Rolling Walk-Forward (`2017–2026`, mọi cửa sổ đều `DD < 10%`).
- **Danh mục 2 trụ cột (0% curve-fit, tham số sách giáo khoa gốc):**
  - Trụ 1 (`Turtle CTA 20/10 + 55/20`): `XAUUSDm`, `BTCUSDm`, `USOILm`, `USDJPYm`, `USTECm` (`NAS100m`).
  - Trụ 2 (`Connors RSI(2)` — WR `62–68%`): `USTECm`, `BTCUSDm` (giảm lỗ năm sideway `2025` xuống `-1.4%`).
  - `RiskGuard` causal: DD ≥ `3.5%` → `0.5x`, DD ≥ `6.0%` → `0.25x`, Daily loss ≥ `2.5%` → `0.0x`.
  - Kết quả OOS 3 năm (`2024–2026`):
    - Swap-Free (1x): `+17.96% | PF 1.39 | DD 6.21% | MC 12m Survival 92.7%` (quỹ `$50k` ~`$203/tháng`).
    - Có Swap `3.5%/năm` + Stress `2x` phí: `+12.42% | PF 1.29 | DD 6.53%` (quỹ `$50k` ~`$141/tháng` > `$110/tháng` chi phí sống).

## 2. Machine Learning (Meta-Labeling)
- **Bẫy Look-Ahead đã bắt & vá (`meta_label_ab.py`):**
  - Đọc đặc trưng nến `i` cho lệnh mở ở `Open` nến `i` gây leak giá đóng cửa → PF nhảy ảo `2.80 / DD 2.17%`.
  - Sau khi khóa cứng sang đặc trưng nến **`i - 1`** đã đóng và chỉ train trên lệnh `exit_time < entry_time`:
    - `1x phí` (`2019–2026`): `baseline PF 1.83 / DD 5.53%` vs **`ml_hard_filter PF 2.38 / DD 3.89%`**.
    - `2x phí Stress`: `baseline PF 1.77 / DD 5.89%` vs **`ml_hard_filter PF 2.41 / DD 4.14%`**.
- **Quy tắc:** Khung Daily ít mẫu (`~600` lệnh/10 năm) → dùng `Logistic Regression` L2 thuần Python, **chưa** dùng Deep Learning/XGBoost sâu.

## 3. Hạ tầng & Exness MT5 Demo (Linux Mint)
- **Lỗi Wine 9.0:** `tobix/pywine:3.11` crash `ucrtbase.dll.crealf` khi nạp `MetaTrader5`/`numpy`.
- **Giải pháp chạy ổn:** `gmag11/metatrader5_vnc:latest` (Wine `11.10`, KasmVNC `http://127.0.0.1:3010`, `mt5linux` `127.0.0.1:8011`, chỉ bind loopback).
- **Khác biệt Exness Demo (`414663024` / `Exness-MT5Trial6` / `trade_mode=0`):**
  - Chọn công ty **`Exness Technologies Ltd`** khi thêm server lần đầu trong MT5.
  - Nasdaq-100 trên Exness tên là **`USTECm`** (không phải `NAS100m`).
  - Lệnh Demo live (2026-12-22): `USOILm SHORT` (`#5670392510`), `USDJPYm LONG` (`#5670392517`, `#5670392520`), đều gắn Hard SL & `magic=202612`.
  - Anti-chase guard đã chặn đúng `BTC_CTA_55` (giá chạy xa `39.5%` so với điểm vào gốc `08/11`).

## 4. Việc cần làm tiếp theo
1. Nối bộ lọc `LogisticRegression` L2 (`meta_label_ab.py`) vào `live/paper_daemon.py` (chế độ shadow log trước khi chặn lệnh).
2. Tự động đồng bộ **Trailing Stop (SL modify)** của `exness_docker_exec.py` lên 3 lệnh Exness Demo đang mở.
3. Theo dõi Demo **2–4 tuần** để đo slippage + swap thực tế của Exness trước khi quyết định thuê Windows VPS.
4. Lưu ý tiết kiệm token: `codex exec` mặc định read-only (chưa hỗ trợ cờ `--full-auto` ở phiên bản đang cài; dùng `-s workspace-write` nếu cần giao sửa file).
