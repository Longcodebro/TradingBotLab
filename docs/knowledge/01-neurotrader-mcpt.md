# 01 — Quy Trình 4 Bước & Kiểm Định Hoán Vị (NeuroTrader)

- **Nguồn:** Video *"Permutation Tests and Trading Strategy Development with Python"* — kênh **neurotrader** (`https://youtu.be/NLBXgSmRBgU`), repo `neurotrader888/mcpt`.
- **Mục tiêu:** Loại bỏ hoàn toàn hiện tượng "học vẹt" nhiễu quá khứ (curve-fitting / data-mining bias).

## Quy trình 4 bước bắt buộc
1. **Bước 1 — Tối ưu trên In-Sample (`Train`):**
   - Viết logic chiến lược đơn giản và tìm bộ tham số tối ưu (ví dụ theo Profit Factor) trên dữ liệu `Train`.
   - *Lưu ý:* Kết quả đẹp ở đây **chưa chứng minh được lợi thế (edge)**.
2. **Bước 2 — In-Sample Monte Carlo Permutation Test (MCPT):**
   - Giữ nguyên đặc tính thống kê của chuỗi giá (phân phối log-returns, độ biến động) nhưng **xáo trộn ngẫu nhiên thứ tự theo thời gian** (tách inter-bar gap và intra-bar `[high, low, close]` shape) để tạo ra nhiều biểu đồ giả không có cấu trúc xu hướng.
   - Chạy lại bước tối ưu trên từng biểu đồ giả để tính **`p-value`**.
   - Nếu `p-value > 0.05` → **Loại bỏ ngay**, vì chiến lược không vượt trội hơn tối ưu trên dữ liệu ngẫu nhiên.
3. **Bước 3 — Walk-Forward Test (OOS):**
   - Chia dữ liệu thành các cửa sổ cuốn chiếu: tối ưu trên quá khứ → khóa tham số chạy trên tương lai kế tiếp → ghép các đoạn Out-of-Sample thành đường cong vốn liên tục.
4. **Bước 4 — Walk-Forward MCPT:**
   - Áp dụng kiểm định hoán vị trực tiếp lên chuỗi Walk-Forward OOS để đo `p-value` cho kết quả Out-of-Sample. Vượt qua bước này mới có bằng chứng thống kê vững chắc về lợi thế thật.
