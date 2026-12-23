# 10 — Cấu Trúc Thị Trường: BoS, CHoCH & Thanh Khoản (Wysetrade)

- **Nguồn:** Video *"MASTER Market Structure in 18 Minutes (Step-by-Step Guide)"* — kênh **Wysetrade** (`https://youtu.be/UHqnIxHQ6uk`).
- **Mục tiêu:** Chuẩn hóa cách đọc cấu trúc thị trường (`Swing High/Low`, `BoS`, `CHoCH`) để tránh nhầm nhịp hồi với đảo chiều.

## 3 Khái niệm cốt lõi
1. **Xác định xu hướng bằng Swing High / Swing Low:**
   - **Uptrend:** `HH` (đỉnh cao hơn) và `HL` (đáy cao hơn).
   - **Downtrend:** `LL` (đáy thấp hơn) và `LH` (đỉnh thấp hơn).
2. **BoS (Break of Structure) — Tiếp diễn xu hướng:**
   - Giá phá vỡ swing point quan trọng **thuận theo chiều xu hướng hiện tại** (ví dụ phá `HH` cũ trong Uptrend).
   - Xác nhận động lượng xu hướng còn khỏe → chờ nhịp hồi (pullback) để vào thuận xu hướng.
3. **CHoCH (Change of Character) — Cảnh báo đảo chiều:**
   - Giá lần đầu phá vỡ mốc cấu trúc **ngược chiều xu hướng** (ví dụ Uptrend không tạo nổi `HH` mới mà đâm thủng `HL` gần nhất).
   - CHoCH chỉ là **tín hiệu cảnh báo sớm**, thường cần thêm retest hoặc một nhịp `BoS` theo chiều mới để xác nhận.

## Quy tắc chuyển sang code Bot
- **Đóng nến (`Close`) vs Râu nến (`Wick`):** Khi lập trình `BoS` / `CHoCH`, ưu tiên yêu cầu **giá đóng nến (`close`) vượt qua swing** để lọc bỏ các cú quét râu giả (liquidity sweep).
- **Đồng bộ đa khung:** Không giao dịch `CHoCH` trên khung nhỏ (`5m`/`15m`) ngược lại cấu trúc mạnh của khung lớn (`4H`/`D1`), vì `CHoCH` khung nhỏ rất thường chỉ là nhịp hồi bình thường của khung lớn.
- **Lọc nhiễu nội bộ:** Bỏ qua các đỉnh/đáy nhỏ lặt vặt, chỉ đánh dấu các swing rõ ràng điều khiển xu hướng chính.
