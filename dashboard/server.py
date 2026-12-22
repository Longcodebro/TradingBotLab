"""Web Bot Monitor Dashboard trắng-đen + Autonomous Live Paper Sync Daemon (15 phút/chu kỳ)."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from evaluation.cta_portfolio_wf import run_cta_oos_suite
from evaluation.prop_challenge_sim import run_full_survival_study
from evaluation.walk_forward import REPORTS_DIR, run_walk_forward_suite
from live.paper_daemon import LIVE_STATUS_JSON, run_live_paper_cycle

INDEX_HTML = Path(__file__).resolve().parent / "index.html"
LATEST_JSON = REPORTS_DIR / "latest_summary.json"
CTA_JSON = REPORTS_DIR / "cta_oos_report.json"
SURVIVAL_JSON = REPORTS_DIR / "survival_study_report.json"

SYNC_INTERVAL_SECONDS = 900  # Tự động đồng bộ nến thật & tính lại Trailing Stop mỗi 15 phút


def _background_survival_loop() -> None:
    """Vòng lặp tự hành cục bộ: cập nhật giá thật, vị thế Demo và sổ sinh tồn định kỳ."""
    while True:
        try:
            run_live_paper_cycle(sync_network=True)
        except Exception as exc:  # pragma: no cover
            print(f"[SurvivalLoop] Cảnh báo đồng bộ: {exc}")
        time.sleep(SYNC_INTERVAL_SECONDS)


class DashboardHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict[str, object], status: int = 200) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/api/live":
            if LIVE_STATUS_JSON.exists():
                data = json.loads(LIVE_STATUS_JSON.read_text(encoding="utf-8"))
            else:
                data = run_live_paper_cycle(sync_network=False)
            self._send_json(data)
            return

        if self.path == "/api/survival":
            if SURVIVAL_JSON.exists():
                data = json.loads(SURVIVAL_JSON.read_text(encoding="utf-8"))
            else:
                data = run_full_survival_study()
            self._send_json(data)
            return

        if self.path == "/api/summary":
            if not LATEST_JSON.exists():
                summary = run_walk_forward_suite()
            else:
                summary = json.loads(LATEST_JSON.read_text(encoding="utf-8"))
            self._send_json(summary)
            return

        if self.path == "/api/cta":
            if CTA_JSON.exists():
                cta = json.loads(CTA_JSON.read_text(encoding="utf-8"))
            else:
                cta = run_cta_oos_suite()
            self._send_json(cta)
            return

        if self.path in ("/", "/index.html"):
            html = INDEX_HTML.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:
        if self.path == "/api/live/sync":
            data = run_live_paper_cycle(sync_network=True)
            self._send_json(data)
            return
        if self.path == "/api/run":
            summary = run_walk_forward_suite()
            self._send_json(summary)
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        print(f"[BotDashboard] {format % args}")


def main(host: str = "127.0.0.1", port: int = 8088) -> None:
    if not LATEST_JSON.exists():
        run_walk_forward_suite()
    if not SURVIVAL_JSON.exists():
        run_full_survival_study()
    if not LIVE_STATUS_JSON.exists():
        run_live_paper_cycle(sync_network=False)

    worker = threading.Thread(target=_background_survival_loop, daemon=True)
    worker.start()

    server = HTTPServer((host, port), DashboardHandler)
    print(f"TradingBotLab Autonomous Survival Monitor: http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
