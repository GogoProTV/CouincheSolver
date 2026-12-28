"""Essaie le site sur ton ordinateur, sans Vercel : python essayer.py, puis http://127.0.0.1:3000"""
import mimetypes
import os
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from api import table  # noqa: E402
from moteur.memoire import Locale  # noqa: E402

PUBLIC = Path(__file__).resolve().parent / "public"
if not os.environ.get("KV_REST_API_URL"):
    table.site.redis = Locale()


class Tout(table.handler):
    def do_GET(self):
        u = self.path.split("?")[0]
        f = PUBLIC / {"/": "index.html", "/style.css": "style.css", "/cartes.js": "cartes.js", "/jeu.js": "jeu.js"}.get(u, "?")
        if u == "/api/table":
            return super().do_GET()
        corps = f.read_bytes() if f.is_file() else b""
        self.send_response(200 if corps else 404)
        self.send_header("Content-Type", (mimetypes.guess_type(f)[0] or "text/plain") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)


if __name__ == "__main__":
    print("http://127.0.0.1:3000", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 3000), Tout).serve_forever()
