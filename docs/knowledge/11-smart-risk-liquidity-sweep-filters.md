# 11 — Bộ Lọc Quét Thanh Khoản (Liquidity Sweep Filters — Smart Risk)

- **Nguồn:** Video *"Stop Trading Liquidity Sweeps Until You Watch This!"* — kênh **Smart Risk** (`https://youtu.be/WNkFCv0CJvI`).
- **Mục tiêu:** Phân biệt **Liquidity Sweep thật** với **Breakout tiếp diễn** để không bị "bắt dao rơi" khi giao dịch Sweep.

## Nguyên tắc cốt lõi
- **Sweep tự nó KHÔNG phải điểm vào lệnh.** Nếu nến đóng cửa dứt khoát ra ngoài vùng đỉnh/đáy (PDH/PDL, đỉnh/đáy phiên Á, Equal Highs/Lows) thì đó thường là **tiếp diễn xu hướng**, không phải quét thanh khoản.

## 4 Bộ lọc bắt buộc
1. **HTF Bias (Thuận xu hướng khung lớn `D1`/`4H`):**
   - Khung lớn tăng → chỉ tìm Sweep **dưới đáy** để Buy.
   - Khung lớn giảm → chỉ tìm Sweep **trên đỉnh** để Sell.
2. **The Reclaim (Đóng nến quay lại bên trong):**
   - Râu nến chọc qua vùng thanh khoản, nhưng **giá đóng cửa phải rút về bên trong** vùng giá cũ.
3. **Displacement / MSS (Xác nhận lực đẩy ngược):**
   - Sau cú quét phải có sóng đẩy mạnh ngược chiều (tạo Fair Value Gap hoặc phá vỡ cấu trúc ngắn hạn `MSS`) xác nhận dòng tiền lớn đã hấp thụ xong.
4. **Entry, SL & Session:**
   - Chờ hồi vào `FVG` / `OB` (hoặc mô hình 2 đáy `W` / 2 đỉnh `M` ở khung nhỏ).
   - **Stop-Loss:** Đặt ngay sau cực trị râu nến quét (nếu giá quay lại phá cực trị đó là sai hoàn toàn).
   - **Target & Session:** Nhắm vùng thanh khoản đối diện (`R:R >= 1:2`), ưu tiên xuất hiện trong phiên London hoặc New York.
