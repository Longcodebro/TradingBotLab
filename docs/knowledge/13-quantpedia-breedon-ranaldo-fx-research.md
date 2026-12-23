# 13 — Nghiên Cứu Định Lượng FX: Học Thuật, Quantpedia & Lý Do Bot Retail Thất Bại

- **Nguồn:**
  - *Breedon & Ranaldo (2013)* — *"Intraday Patterns in FX Returns and Order Flow"* (*Journal of Money, Credit and Banking* / Swiss National Bank WP 2011-04).
  - *Quantpedia FX Taxonomy* — Carry, Time-Series Momentum, Value (PPP), Seasonality.
  - Tổng hợp thực chứng về Transaction Costs, Volatility Targeting & Correlation Risk trong FX Quant.

## 1. Các hiệu ứng có bằng chứng thống kê thật trên `EUR/USD`
1. **Intraday Time-of-Day Seasonality (Breedon & Ranaldo, 2013):**
   - Đồng tiền có xu hướng **giảm trong giờ làm việc nội địa** và **tăng trong giờ giao dịch nước ngoài** do thiên lệch mua ngoại tệ nội địa (*domestic-currency bias*) và áp lực tồn kho của dealer.
   - Cụ thể trên **`EUR/USD`**: đồng EUR thường có xu hướng yếu đi vào buổi sáng phiên châu Âu (London) và hồi phục/mạnh lên trong phiên Mỹ (New York).
2. **Time-Series Momentum & Rate Momentum (Quantpedia):**
   - Các đồng tiền có xu hướng duy trì sóng kéo dài nhiều tuần–tháng khi kỳ vọng lãi suất giữa ECB và Fed dịch chuyển.
3. **Calendar / Turn-of-Month Seasonality:**
   - Dòng tiền hedging doanh nghiệp và tái cân bằng danh mục quỹ lớn cuối tháng/đầu tháng tạo ra các cửa sổ thanh khoản và lệch cung/cầu lặp lại.

## 2. Vì sao các chiến lược kỹ thuật Retail trên `EUR/USD` thường thất bại?
1. **Chi phí giao dịch bào mòn (`Transaction Costs`):**
   - Chiến lược đánh ngắn (`5–15 pips/lệnh`) bị `spread + commission + slippage + swap` ăn sạch biên lợi nhuận mỏng.
2. **Biến động co cụm & Đổi pha (`Volatility Clustering & Regime Shift`):**
   - FX chuyển pha liên tục giữa tích lũy hẹp và bùng nổ mạnh; mô hình không có **Volatility Targeting** (co giãn khối lượng theo biến động thực tế) sẽ gãy nặng khi biến động tăng vọt.
3. **Rủi ro tương quan ẩn (`Implicit USD Correlation`) & Thiếu đa dạng hóa:**
   - Chạy nhiều bot trên cùng 1 cặp (`EURUSD`) hoặc nhiều cặp cùng gốc `USD` dễ làm tài khoản cùng thua lỗ đồng loạt khi `USD` có cú sốc vĩ mô.
   - Quỹ định lượng bền vững thường kết hợp **nhiều tài sản ít tương quan** (FX + Vàng + Chỉ số + Crypto) và **nhiều phong cách** (Momentum + Mean Reversion + Seasonality).
