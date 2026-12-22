"""Web Bot Monitor Dashboard tối giản trắng-đen (pure Python stdlib, 0 phụ thuộc ngoài)."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from evaluation.cta_portfolio_wf import run_cta_oos_suite
from evaluation.walk_forward import REPORTS_DIR, run_walk_forward_suite

INDEX_HTML = Path(__file__).resolve().parent / "index.html"
LATEST_JSON = REPORTS_DIR / "latest_summary.json"
CTA_JSON = REPORTS_DIR / "cta_oos_report.json"


class DashboardHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict[str, object], status: int = 200) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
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
    server = HTTPServer((host, port), DashboardHandler)
    print(f"TradingBotLab Monitor (trắng-đen tối giản): http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
