# AGENTS.md — AI Harness & Quant Rules (TradingBotLab)

Tài liệu này là **luật gốc cho mọi AI Agent** làm việc trong repo `TradingBotLab` (tách riêng với web xem chart `TradingChart`).

---

## 1. Mục tiêu & Giới hạn an toàn
- **Mục tiêu:** Nghiên cứu, xây dựng, kiểm chứng độc lập các bot giao dịch (`trend_pullback`, `range_mean_reversion`, `volatility_breakout`, `liquidity_sweep`), bộ nhận diện trạng thái thị trường (`regime/`), và bộ định tuyến (`router/`).
- **Hard Safety Guardrail:** Mọi kết nối broker sau này **CHỈ** được phép dùng tài khoản DEMO (`validate_demo_account` 2 lớp trong `core/broker_safety.py`). Cấm tuyệt đối giao dịch tiền thật khi chưa được phép rõ ràng.
- Không bao giờ lưu mật khẩu/API key trong git; chỉ đọc qua `.env`.

---

## 2. 6 Bất biến định lượng (Cấm vi phạm)
1. **Zero Look-Ahead trong `features/`:** Mọi đặc trưng (`ADX`, `EMA slope`, `ER`, `ATR%`, `BB BW`, `Z-Score`, `Hurst`, `Donchian`, `Swings`) phải **causal 100%** và vượt qua **Causal Perturbation Test** (đổi nến `t+1..N` không được đổi giá trị tại `0..t`).
2. **Cấm Shuffle Dữ Liệu Thời Gian (`datasets/splitter.py`):** Mọi phép chia `Train / OOS` bắt buộc tuân thủ `max(train.time) < min(oos.time)` kèm `purge_bars`.
3. **Kỷ luật tham số (`bots/`):** Mỗi bot tối đa 4 tham số cốt lõi, **bắt buộc SL cứng**; cấm martingale/DCA gồng lỗ.
4. **Hysteresis chống nhiễu chuyển pha (`regime/`):** Chỉ đổi regime khi giữ vững `min_confirm_bars` nến liên tiếp; `router/` không đóng ngang vị thế đang mở của bot cũ khi mới chớm đổi pha.
5. **Đánh giá trung thực (`evaluation/`):** Chạy qua `core/backtester.py` (`CostModel` + `worst_case SL/TP` + `PropFirmEvaluator`); cấm chỉnh tham số trên tập OOS 30%.
6. **Ranh giới phụ thuộc:** `core/` và `features/` là **pure Python + numpy/math**, cấm import `fastapi`, `sqlite3`, `httpx`, `websockets`, `psycopg`.

---

## 3. Lệnh kiểm chứng bắt buộc
```bash
./scripts/verify.sh
```
Mọi task chỉ được coi là xong khi `./scripts/verify.sh` chạy **PASS 100%** sau lần sửa cuối cùng.
