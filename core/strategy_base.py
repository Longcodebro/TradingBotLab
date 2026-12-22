from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass

from core.bar_view import BarWindow
from core.models import Bar


@dataclass(frozen=True, slots=True)
class ParamSpec:
    name: str
    type: str  # "int" | "float" | "bool"
    default: int | float | bool
    min: float | None = None
    max: float | None = None
    step: float | None = None
    label: str = ""


@dataclass(frozen=True, slots=True)
class OrderIntent:
    action: str  # "buy" | "sell" | "close"
    sl: float | None = None
    tp: float | None = None
    qty: float | None = None
    tag: str = ""


class StrategyContext:
    def __init__(
        self,
        idx: int,
        bars: BarWindow,
        position_side: str | None,
        equity: float,
        logs: list[str],
    ) -> None:
        self.idx = idx
        self.bars = bars
        self.position_side = position_side
        self.equity = equity
        self._intents: list[OrderIntent] = []
        self._logs = logs

    @property
    def bar(self) -> Bar:
        return self.bars[self.idx]

    @property
    def has_open_position(self) -> bool:
        return self.position_side is not None

    def buy(
        self,
        sl: float | None = None,
        tp: float | None = None,
        qty: float | None = None,
        tag: str = "",
    ) -> None:
        self._intents.append(OrderIntent(action="buy", sl=sl, tp=tp, qty=qty, tag=tag))

    def sell(
        self,
        sl: float | None = None,
        tp: float | None = None,
        qty: float | None = None,
        tag: str = "",
    ) -> None:
        self._intents.append(OrderIntent(action="sell", sl=sl, tp=tp, qty=qty, tag=tag))

    def close_position(self, tag: str = "signal") -> None:
        self._intents.append(OrderIntent(action="close", tag=tag))

    def log(self, message: str) -> None:
        if len(self._logs) < 500:
            self._logs.append(f"[{self.bar.time}] {message}")

    def consume_intents(self) -> list[OrderIntent]:
        out = list(self._intents)
        self._intents.clear()
        return out


class BaseStrategy(ABC):
    id: str = "base"
    name: str = "Base Strategy"
    description: str = ""
    params_schema: list[ParamSpec] = []

    def __init__(self, params: dict[str, int | float | bool]) -> None:
        merged: dict[str, int | float | bool] = {p.name: p.default for p in self.params_schema}
        merged.update(params)
        self.params = merged

    def prepare(self, bars: Sequence[Bar]) -> None:
        """Tính sẵn các chuỗi indicator causal (EMA, RSI, BB) để on_bar chạy O(1)."""
        return None

    @abstractmethod
    def on_bar(self, ctx: StrategyContext) -> None:
        raise NotImplementedError
