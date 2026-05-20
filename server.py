from __future__ import annotations

import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)

import cgi
import base64
import json
import mimetypes
import os
import shutil
import tempfile
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from matcher_engine import OUTPUT_DIR, match_files


ROOT = Path(__file__).resolve().parent
UPLOAD_DIR = ROOT / "uploads"


class MvpHandler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        path = unquote(path.split("?", 1)[0].split("#", 1)[0])
        if path.startswith("/download/"):
            return str((ROOT / "outputs" / Path(path).name).resolve())
        relative = path.lstrip("/") or "index.html"
        return str((ROOT / relative).resolve())

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, status_code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path == "/api/match-base64":
            self.handle_base64_match()
            return
        if self.path != "/api/match":
            self.send_json(404, {"error": "not_found"})
            return
        try:
            form = cgi.FieldStorage(
                fp=self.rfile,
                headers=self.headers,
                environ={
                    "REQUEST_METHOD": "POST",
                    "CONTENT_TYPE": self.headers.get("Content-Type", ""),
                    "CONTENT_LENGTH": self.headers.get("Content-Length", "0"),
                },
            )
            cert_item = form["certFile"] if "certFile" in form else None
            ledger_item = form["ledgerFile"] if "ledgerFile" in form else None
            if cert_item is None or ledger_item is None or not getattr(cert_item, "filename", "") or not getattr(ledger_item, "filename", ""):
                self.send_json(400, {"error": "missing_files", "message": "请同时上传认证清单和进项税明细账。"})
                return

            UPLOAD_DIR.mkdir(exist_ok=True)
            tmp = UPLOAD_DIR / f"run_{int(time.time() * 1000)}"
            tmp.mkdir()
            cert_path = tmp / Path(cert_item.filename).name
            ledger_path = tmp / Path(ledger_item.filename).name
            with cert_path.open("wb") as handle:
                shutil.copyfileobj(cert_item.file, handle)
            with ledger_path.open("wb") as handle:
                shutil.copyfileobj(ledger_item.file, handle)
            report = match_files(cert_path, ledger_path)
            self.send_json(200, report)
        except Exception as exc:
            self.send_json(500, {"error": "match_failed", "message": str(exc)})

    def handle_base64_match(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            cert_item = payload.get("certFile") or {}
            ledger_item = payload.get("ledgerFile") or {}
            if not cert_item.get("contentBase64") or not ledger_item.get("contentBase64"):
                self.send_json(400, {"error": "missing_files", "message": "请同时上传认证清单和进项税明细账。"})
                return

            UPLOAD_DIR.mkdir(exist_ok=True)
            tmp = UPLOAD_DIR / f"run_{int(time.time() * 1000)}"
            tmp.mkdir()
            cert_path = tmp / Path(cert_item.get("name") or "certification.xlsx").name
            ledger_path = tmp / Path(ledger_item.get("name") or "ledger.xlsx").name
            cert_path.write_bytes(base64.b64decode(cert_item["contentBase64"]))
            ledger_path.write_bytes(base64.b64decode(ledger_item["contentBase64"]))
            report = match_files(cert_path, ledger_path)
            self.send_json(200, report)
        except Exception as exc:
            self.send_json(500, {"error": "match_failed", "message": str(exc)})

    def do_GET(self):
        if self.path.startswith("/download/"):
            file_path = ROOT / "outputs" / Path(unquote(self.path)).name
            if not file_path.exists():
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(str(file_path))[0] or "application/octet-stream")
            self.send_header("Content-Disposition", f'attachment; filename="{file_path.name}"')
            self.send_header("Content-Length", str(file_path.stat().st_size))
            self.end_headers()
            with file_path.open("rb") as handle:
                shutil.copyfileobj(handle, self.wfile)
            return
        super().do_GET()


def main():
    os.chdir(ROOT)
    OUTPUT_DIR.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 8765), MvpHandler)
    print("MVP server running at http://127.0.0.1:8765")
    server.serve_forever()


if __name__ == "__main__":
    main()
