# 07 — Chiến Lược SMC 5 Quy Tắc Cơ Học (Lewis Kelly)

- **Nguồn:** Video *"Copy This 5 Rule SMC Trading Strategy (Backtested Results)"* — kênh **Lewis Kelly** (`https://youtu.be/v4qwe618tuw`).
- **Mục tiêu:** Hệ thống hóa SMC thành 5 bước cơ học tuần tự, tránh vào lệnh cảm tính.

## 5 Quy tắc tuần tự
1. **Rule 1 — Directional Bias (Cấu trúc khung lớn):**
   - Dùng khung lớn (`1h` / `4h`) xác định xu hướng chính (`HH/HL` tăng hoặc `LH/LL` giảm). Cấm đánh ngược xu hướng chính.
2. **Rule 2 — Time & Price (Khung giờ phiên):**
   - Chỉ giao dịch trong phiên thanh khoản cao (**London Open / New York Open**); đứng ngoài ở giờ thanh khoản thấp (phiên Á).
3. **Rule 3 — Liquidation (Quét thanh khoản / Inducement):**
   - Chờ giá quét qua đỉnh/đáy phiên Á hoặc các vùng `equal highs/lows` để bẫy phe breakout sớm trước khi đi đúng hướng.
4. **Rule 4 — Reversal Confirmation (Xác nhận phá cấu trúc MSS/ChoCh):**
   - Sau khi quét thanh khoản, quan sát khung nhỏ (`5m`/`15m`) chờ nến xung lực phá vỡ swing gần nhất theo hướng xu hướng chính.
5. **Rule 5 — POI Entry (Vào lệnh tại OB / FVG / IFVG):**
   - Chờ giá hồi về **Order Block (OB)** hoặc **Fair Value Gap (FVG)** mới hình thành để vào lệnh.
   - Stop-Loss đặt ngay sau đỉnh/đáy vừa quét; Take-Profit nhắm vùng thanh khoản đối diện (thường hướng tới `R:R >= 1:2` hoặc `1:3`).

## Lưu ý lượng hóa thành code Bot (chống Look-Ahead)
- Khi chuyển Rule 3–5 sang code Python trên `EURUSD` (`15m`/`1h`), **tuyệt đối không dùng thuật toán tìm đỉnh/đáy nhìn trộm tương lai** (fractal chỉ được xác nhận sau khi đủ `k` nến bên phải đã đóng).
- Phải kiểm chứng lại bằng **chi phí thật Exness + MCPT (`p-value`)** trên `Train` và `Valid` thay vì tin vào tỷ lệ thắng/R:R từ backtest thủ công.
