# 12 — Tổng Hợp Khái Niệm ICT: Liquidity, FVG, Order Blocks & Power of Three (Pro Trading School)

- **Nguồn:** Video *"Learn Every ICT Concept in 17 Minutes (Liquidity, FVG, Order Blocks & More)"* — kênh **Pro Trading School** (`https://youtu.be/QQijkhheJ9g`).
- **Mục tiêu:** Chuẩn hóa định nghĩa toán học/hình học của các khái niệm ICT để có thể lập trình chính xác thành chỉ báo causal.

## 4 Khái niệm cốt lõi
1. **Power of Three (AMD — Accumulation / Manipulation / Distribution):**
   - **Accumulation:** Thị trường đi ngang tích lũy thanh khoản (thường ở phiên Á).
   - **Manipulation:** Nhịp phá giả một đầu biên độ tích lũy (thường đầu phiên London) để quét Stop-Loss của retail.
   - **Distribution (Expansion):** Sóng đẩy thật chạy mạnh theo hướng ngược lại về vùng thanh khoản đối diện.
2. **Fair Value Gap (FVG — Cấu trúc 3 nến):**
   - **Bullish FVG (tại nến đóng `i`):** `low[i] > high[i - 2]` (vùng `[high[i - 2], low[i]]`).
   - **Bearish FVG (tại nến đóng `i`):** `high[i] < low[i - 2]` (vùng `[high[i], low[i - 2]]`).
   - Chỉ xác nhận FVG **sau khi nến `i` đã đóng** (100% causal).
3. **Order Block (OB):**
   - Cây nến ngược chiều cuối cùng ngay trước sóng đẩy mạnh gây phá vỡ cấu trúc (`BoS` / `MSS`), dùng làm vùng chờ hồi về (retest) nếu chưa bị lấp (unmitigated).
4. **Liquidity & Liquidity Traps:**
   - Đỉnh/đáy phiên, Equal Highs/Lows là nơi tập trung SL — thường bị quét trước khi xu hướng thật bắt đầu.
