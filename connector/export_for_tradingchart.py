import json
from dataclasses import asdict
from pathlib import Path

from core.backtester import BacktestResult


def export_trades_for_tradingchart(
    result: BacktestResult,
    bot_id: str,
    symbol: str,
    out_path: str | Path,
) -> Path:
    """Xuất danh sách lệnh & markers ra JSON chuẩn để TradingChart có thể đọc/hiển thị."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "bot_id": bot_id,
        "symbol": symbol,
        "metrics": asdict(result.metrics),
        "prop_summary": asdict(result.prop_summary),
        "trades": [asdict(t) for t in result.trades],
        "markers": [asdict(m) for m in result.markers],
    }
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target
