"""Web server for the Pi and the PC.

    python -m airgun.server --db shots.db --port 8080 --dev

Run it in the folder that holds index.html. The phone test page does not use
this file: there, backend.js calls App.handle_json() directly."""
import argparse
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .api import App

ROOT = Path(__file__).resolve().parent.parent
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css",
         ".js": "text/javascript", ".woff2": "font/woff2"}


def make_handler(app):
    lock = threading.Lock()

    class Handler(SimpleHTTPRequestHandler):
        def reply(self, status, ctype, data):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def run(self):
            path = self.path.split("?")[0]
            if path.startswith("/api/"):
                try:
                    size = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(size)) if 0 < size < 100_000 else None
                except ValueError:
                    return self.reply(400, "application/json", b'{"error": "Bad request"}')
                with lock:
                    status, ctype, out = app.handle(self.command, self.path, body)
                return self.reply(status, ctype, out.encode())
            file = (ROOT / (path.lstrip("/") or "index.html")).resolve()
            if (self.command != "GET" or file.suffix not in TYPES
                    or ROOT not in file.parents or not file.is_file()):
                return self.reply(404, "text/plain", b"Not found")
            self.reply(200, TYPES[file.suffix], file.read_bytes())

        do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = run

        def log_message(self, *args):
            pass

    return Handler


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", default="airgun.db")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--dev", action="store_true", help="simulated shots and SQL page")
    a = p.parse_args()
    try:
        server = ThreadingHTTPServer(("", a.port), make_handler(App(a.db, a.dev)))
    except OSError as e:
        raise SystemExit(f"Cannot use port {a.port} ({e}).\n"
                         f"Another program may have it. Try --port {a.port + 10}")
    print(f"http://localhost:{a.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
