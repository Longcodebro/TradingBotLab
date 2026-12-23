# 09 — Kế Hoạch Giao Dịch & Bảo Vệ Vốn (Smart Risk)

- **Nguồn:** Video *"The Only Day Trading Plan You Need in 2026"* — kênh **Smart Risk** (`https://youtu.be/795tKU5Zxu8`).
- **Mục tiêu:** Xây dựng kế hoạch giao dịch nhất quán dựa trên vùng cung/cầu, Order Block và kỷ luật bảo vệ vốn.

## 4 Trụ cột của kế hoạch
1. **Top-Down Context (Phân tích từ trên xuống):**
   - Luôn xác định xu hướng/trạng thái ở khung lớn (`D1` / `4H`) trước khi tìm điểm vào ở khung nhỏ.
   - Theo dõi tương quan liên thị trường (ví dụ các cặp tiền cùng chiều hoặc chỉ số tương quan) để phát hiện phân kỳ (`SMT Divergence`).
2. **Execution tại POI + LTF Confirmation:**
   - Tập trung vào các vùng giá có xác suất cao: **Order Block (OB)**, **Supply/Demand**, **Fair Value Gap (FVG)** và **Liquidity Sweeps**.
   - Chờ xác nhận đảo chiều cấu trúc ở khung nhỏ (`LTF`) thay vì đặt lệnh mù quáng.
3. **Capital Preservation (Bảo vệ vốn cứng):**
   - Rủi ro cố định nhỏ mỗi lệnh (với tài khoản thi quỹ Prop Firm cần hạ xuống `0.25%–0.5%` theo nguyên tắc Mulham).
   - Bắt buộc Stop-Loss tại điểm vô hiệu hóa cấu trúc.
   - **Dừng giao dịch trong ngày nếu thua 2 lệnh liên tiếp** để tránh trượt dài theo cảm xúc / nhiễu thị trường.
4. **Kỷ luật & Nhật ký (Journaling):**
   - Ưu tiên ít lệnh nhưng đúng chuẩn **A+ setup** thay vì giao dịch liên tục.
   - Lưu nhật ký lệnh đầy đủ để rà soát lại hàng tuần.
