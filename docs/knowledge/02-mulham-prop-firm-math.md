# 02 — Toán Học Thi Quỹ Prop Firm (Mulham Trading)

- **Nguồn:** Video *"The Math of Winning in Prop Firms"* — kênh **Mulham Trading** (`https://youtu.be/vGSpbspmGoM`).
- **Mục tiêu:** Hiểu đúng cấu trúc toán học của tài khoản thi quỹ để tối đa xác suất Pass và giữ quỹ.

## Các nguyên lý toán học cốt lõi
1. **Vốn danh nghĩa ≠ Vốn rủi ro thực:**
   - Tài khoản `$50,000` với giới hạn Max Drawdown `10%` (`$5,000`) nghĩa là **vốn chịu rủi ro thật chỉ có `$5,000`**.
   - Đặt rủi ro `1%` tài khoản danh nghĩa (`$500`) thực chất là đánh **`10%` vốn thật mỗi lệnh** — chuỗi thua 10 lệnh là trượt quỹ.
   - Mức rủi ro an toàn thường nằm ở **`0.25% – 0.50%` tài khoản danh nghĩa** cho mỗi lệnh.
2. **Kỳ vọng toán học (`Expectancy`):**
   $$\text{Expectancy} = (\text{Win Rate} \times \text{Avg Win}) - (\text{Loss Rate} \times \text{Avg Loss})$$
   Mọi chiến lược phải giữ `Expectancy > 0` **sau khi trừ đủ spread + commission + slippage**.
3. **Tác động của Phương sai & Chuỗi thua (Variance & Losing Streaks):**
   - Hai bot có cùng Expectancy nhưng nếu chuỗi thua ngẫu nhiên rơi vào đầu chu kỳ thi sẽ chạm **Daily Loss (`5%`)** hoặc **Max DD (`10%`)** và bị loại ngay.
   - Bắt buộc chạy **Monte Carlo Simulation** (xáo trộn thứ tự các lệnh hàng nghìn lần) để đo xác suất Pass trước khi chạm DD.
4. **Các luật bóp nghẹt lợi thế & EV ròng:**
   - **Trailing Drawdown (đặc biệt intraday trailing)** và **Consistency Rule** làm giảm hiệu quả của các chiến lược gồng lãi dài hoặc ăn đậm trong 1 ngày.
   - Cần tính cả **chi phí mua lại challenge khi trượt** vào bài toán Expected Value (EV) dài hạn.
