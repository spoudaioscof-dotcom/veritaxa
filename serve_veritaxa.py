"""Servidor HTTP local leve para pré-visualização imediata do VERITAXA."""
from __future__ import annotations

import http.server
import socketserver
from pathlib import Path

PORT = 8787
WEB_DIR = Path(__file__).resolve().parent / "web"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)


if __name__ == "__main__":
    with socketserver.TCPServer(("127.0.0.1", PORT), QuietHandler) as httpd:
        print(f"VERITAXA rodando localmente em http://127.0.0.1:{PORT}/")
        httpd.serve_forever()
