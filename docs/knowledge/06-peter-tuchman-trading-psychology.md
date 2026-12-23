# 06 — Tâm Lý & Kỷ Luật Giao Dịch (Peter Tuchman — "Einstein of Wall Street")

- **Nguồn:** Video *"The Truth About Trading Psychology"* — kênh **Einstein of Wall Street** (`https://youtu.be/3tSItZozMtQ`, **Peter Tuchman** — Floor Broker hơn 40 năm tại NYSE).
- **Mục tiêu:** Hiểu nguyên nhân tâm lý khiến phần lớn trader thua lỗ và chuyển hóa thành **chốt chặn kỷ luật cứng** trong code bot.

## Các nguyên tắc cốt lõi từ video
1. **Kiểm soát cảm xúc (Thuật toán không hoảng loạn, con người thì có):**
   - Thị trường bị chi phối bởi nỗi sợ (Fear), FOMO và tâm lý bầy đàn.
   - Lợi thế của bot là không hoảng loạn; nhưng rủi ro lớn nhất của người chạy bot là tự ý tắt bot, gồng lỗ hoặc sửa tham số giữa chừng vì sợ hãi / kỳ vọng.
2. **Quản trị rủi ro quan trọng hơn "làm giàu nhanh":**
   - Giao dịch là trò chơi xác suất dài hạn, không phải trò chơi điện tử hay làm giàu qua đêm.
   - **Không bao giờ giao dịch thiếu Stop-Loss**, tránh tuyệt đối **Revenge Trading** (vào lệnh trả thù ngay sau khi vừa thua) và **Overtrading** (giao dịch quá nhiều khi không có tín hiệu chuẩn).

## Chuyển hóa thành luật cứng cho Bot
- **Hard Stop-Loss bắt buộc:** Từ chối mọi tín hiệu không có SL rõ ràng.
- **Chống Overtrading & Revenge Trading:** Giới hạn số lệnh tối đa trong ngày (`max_trades_per_day`), đặt thời gian nghỉ (`cooldown`) sau lệnh thua và kích hoạt phanh khẩn cấp khi lỗ ngày chạm ngưỡng (`daily_loss_brake`).
