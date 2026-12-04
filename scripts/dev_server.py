# -*- coding: utf-8 -*-
"""
Máy chủ cục bộ chạy khocongcu mô phỏng đúng subpath GitHub Pages (`/kho-cong-cu/`).
Sử dụng:
    python scripts/dev_server.py [port]
Mặc định: http://127.0.0.1:8080/kho-cong-cu/
"""
import os
import sys
import mimetypes
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFIX = "/kho-cong-cu"

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/javascript", ".mjs")
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("application/octet-stream", ".bcmap")


class KhoCongCuHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        clean = self.path.split("?", 1)[0].split("#", 1)[0]
        if clean == "/" or clean == PREFIX:
            self.send_response(302)
            self.send_header("Location", PREFIX + "/")
            self.end_headers()
            return
        super().do_GET()

    def translate_path(self, path: str) -> str:
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if clean.startswith(PREFIX + "/"):
            rel = clean[len(PREFIX) + 1 :]
        elif clean == PREFIX or clean == "/":
            rel = ""
        else:
            return os.path.join(ROOT, "__NOT_UNDER_SUBPATH__", clean.lstrip("/"))

        if rel == "" or rel.endswith("/"):
            rel += "index.html"
        full = os.path.join(ROOT, rel.replace("/", os.sep))
        if os.path.isdir(full):
            full = os.path.join(full, "index.html")
        return full

    def log_message(self, fmt, *args):
        # Chỉ in lỗi HTTP >= 400 để giữ log sạch khi sử dụng
        if len(args) >= 2 and str(args[1]).startswith(("4", "5")):
            print(f"[DEV] {self.address_string()} - {fmt % args}", flush=True)


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    srv = ThreadingHTTPServer(("127.0.0.1", port), KhoCongCuHandler)
    print(f"Đang phục vụ khocongcu tại: http://127.0.0.1:{port}{PREFIX}/", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
