from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CostModel:
    """Mô hình phí thực chiến: spread tuyệt đối, slippage (basis points), và phí hoa hồng."""

    commission_rate: float = 0.0004  # 0.04% mặc định (chuẩn Taker futures/crypto)
    slippage_bps: float = 2.0        # 2 bps = 0.02%
    spread: float = 0.0              # Spread tuyệt đối theo đơn vị giá

    def apply_price(self, raw_price: float, is_buy: bool) -> float:
        half_spread = self.spread / 2.0
        slip = raw_price * (self.slippage_bps / 10_000.0)
        return raw_price + half_spread + slip if is_buy else raw_price - half_spread - slip

    def compute_commission(self, fill_price: float, qty: float) -> float:
        return abs(fill_price * qty) * self.commission_rate
