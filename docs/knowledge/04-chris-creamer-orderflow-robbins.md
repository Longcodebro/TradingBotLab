# 04 — Khung Giao Dịch Vô Địch Robbins Cup (Chris Creamer)

- **Nguồn:** Video *"Trading WORLD CHAMPION Reveals the Orderflow Strategy That Won the Robbins Cup"* — kênh **IQ Capital** (`https://youtu.be/PL7LKUsCgIQ`).
- **Mục tiêu:** Quy trình ra quyết định có kỷ luật cao theo cấu trúc thị trường & thanh khoản, loại bỏ lệnh nhiễu.

## Quy trình 3 tầng: `Environment → Location → Confirmation`
1. **Environment (Bối cảnh chế độ thị trường):**
   - Phân biệt ngày đang ở pha **Mean-Reverting (đi ngang/nén)** hay **Trending (mở rộng mạnh)** bằng cấu trúc khung lớn (`1h`/`4h`) và Gamma Exposure (GEX) trên thị trường phái sinh.
2. **Location (Vị trí — Không đuổi giá):**
   - Theo Auction Market Theory, chỉ chờ giá hồi về **Value Area** hoặc vùng hồi sâu (ví dụ vùng Fibonacci `0.705 – 0.886`).
   - Cấm mua ở vùng đắt (Premium) và cấm bán ở vùng rẻ (Discount).
3. **Confirmation (Xác nhận hấp thụ — Absorption / Failed Push):**
   - Quan sát phe tấn công (ví dụ phe bán chủ động đẩy phá đáy) nhưng giá không giảm tiếp được do bị hấp thụ → vào lệnh khi phe đối diện mất kiểm soát.
4. **Tight Risk & Kỷ luật:**
   - Đặt Stop-Loss **cực sát ngay bên kia điểm sai cấu trúc** (vùng vừa bị bẫy) để giữ R:R bất đối xứng.
   - Loại bỏ hoàn toàn các lệnh vào cho đỡ buồn (*boredom trades*).

## Quy đổi sang dữ liệu `EURUSD` MT5 (không có GEX & Bid/Ask Footprint)
- **Thay thế Environment:** Dùng xu hướng `D1`/`H4` + `atr_pct_rank` + `bb_width_pct`.
- **Thay thế Location:** Dùng `donchian_pos_20` / vùng hồi `0.62–0.88` của swing gần nhất.
- **Thay thế Confirmation:** Dùng nến rút râu từ chối (Liquidity Sweep / Failed Push) kết hợp `<TICKVOL>` tăng vọt.
