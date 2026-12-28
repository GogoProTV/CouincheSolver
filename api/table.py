"""La seule adresse du serveur : /api/table?r=... Les pages sont dans le dossier public."""
import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from moteur.salle import Refus  # noqa: E402
from moteur.site import Erreur, Site  # noqa: E402

site = Site()


class handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _faire(self, methode):
        code = 200
        try:
            q = dict(parse_qsl(urlsplit(self.path).query))
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 <= n <= 4096:
                raise Erreur(413, "Demande trop longue.")
            corps = json.loads(self.rfile.read(n) or b"{}") if methode == "POST" else {}
            if not isinstance(corps, dict):
                raise ValueError
            r = site.demande(methode, q.pop("r", ""), q, corps, self.headers.get("X-Cle") or "")
        except Refus as e:
            code, r = 409, {"erreur": str(e)}
        except Erreur as e:
            code, r = e.code, {"erreur": str(e)}
        except (ValueError, KeyError, TypeError, AttributeError):
            import traceback
            traceback.print_exc()  # visible dans les journaux de Vercel
            code, r = 400, {"erreur": "Demande invalide."}
        except OSError:
            code, r = 503, {"erreur": "La base de données ne répond pas. Je réessaie."}
        t = json.dumps(r, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(code)
        for k, v in (("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(t))), ("Cache-Control", "no-store")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(t)

    def do_GET(self):
        self._faire("GET")

    def do_POST(self):
        self._faire("POST")
