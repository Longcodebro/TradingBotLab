# 03 — Reinforcement Learning cho EURUSD (CodeTrading)

- **Nguồn:** Video *"I Trained a Reinforcement Learning Bot to Trade EURUSD in Python"* — kênh **CodeTrading** (`https://youtu.be/oW4hgB1vIoY`).
- **Mục tiêu:** Hiểu cách dựng môi trường RL cho `EURUSD 1h` và các giới hạn thực tế.

## Cấu trúc kỹ thuật
- Dùng `Stable-Baselines3` (`PPO` / `A2C`) + `Gymnasium` trên dữ liệu lịch sử `EURUSD 1h`:
  - **State (Observation):** Cửa sổ các chỉ báo / đặc trưng tại thời điểm `t` (phải dùng chuỗi dừng, không đưa giá `Close` thô).
  - **Action:** `Hold`, `Buy`, `Sell`.
  - **Reward:** Phần thưởng theo biến động equity / lợi nhuận (có thể thiết kế phạt nặng Drawdown để phù hợp luật Prop Firm).

## Lưu ý thực chiến & Rủi ro
- RL trên dữ liệu tài chính **rất dễ học vẹt (overfitting)** tập `Train` và kết quả kém ổn định giữa các seed.
- Chỉ nên dùng RL làm **mô hình đối chứng** sau khi đã có chiến lược Baseline sạch trên `Train + Valid`, và phải kiểm chứng lại bằng dữ liệu `Valid`/`Test` + `MCPT`.
