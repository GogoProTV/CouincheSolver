"""La mémoire partagée du site : une base Redis (Upstash), appelée par Internet. Vercel n'en garde aucune
lui-même, car chaque demande peut arriver sur une machine différente."""
from __future__ import annotations

import http.client
import json
import os
import threading
import time
from urllib.parse import urlsplit


class Absente(Exception):
    pass


class Redis:
    def __init__(self):
        e = os.environ
        self.url = e.get("KV_REST_API_URL") or e.get("UPSTASH_REDIS_REST_URL")
        self.cle = e.get("KV_REST_API_TOKEN") or e.get("UPSTASH_REDIS_REST_TOKEN")
        if not self.url or not self.cle:
            raise Absente
        self.fil = threading.local()

    def __call__(self, *commande):
        corps, u = json.dumps([str(c) for c in commande]).encode(), urlsplit(self.url)
        for essai in range(2):  # la connexion reste ouverte d'une commande à l'autre : bien plus rapide
            c, neuve = getattr(self.fil, "c", None), False
            if c is None:
                c, neuve = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.netloc, timeout=10), True
            self.fil.c = None
            try:
                c.request("POST", u.path or "/", corps, {"Authorization": f"Bearer {self.cle}", "Content-Type": "application/json"})
                r = c.getresponse()
                x = json.loads(r.read())
            except (OSError, http.client.HTTPException, ValueError) as e:
                c.close()
                if neuve or essai:
                    raise OSError("base de données injoignable") from e
                continue  # la connexion gardée s'était fermée. Au pire la commande passe deux fois : sans danger ici
            if r.status != 200 or "error" in x:
                c.close()
                raise OSError(f"base de données : {x.get('error', r.status)}")
            self.fil.c = c
            return x["result"]


class Locale:
    """La même chose dans ce programme, pour essayer le site sur son ordinateur (essayer.py)."""

    def __init__(self):
        self.d, self.v = {}, threading.Lock()

    def _lire(self, k):
        v, fin = self.d.get(k, (None, 0))
        return v if fin > time.time() else None

    def __call__(self, nom, *a):
        a = [str(x) for x in a]
        with self.v:
            if nom == "GET":
                return self._lire(a[0])
            if nom == "MGET":
                return [self._lire(k) for k in a]
            if nom == "SET":
                if "NX" in a and self._lire(a[0]) is not None:
                    return None
                self.d[a[0]] = (a[1], time.time() + int(a[a.index("EX") + 1]))
                return "OK"
            if nom == "EVAL" and a[0] == RANGER:
                kv, ke, avant, apres, etat, duree = a[2:]
                if (self._lire(kv) or "") != avant:
                    return 0
                self.d[kv], self.d[ke] = (apres, time.time() + int(duree)), (etat, time.time() + int(duree))
                return 1
            if nom == "EVAL" and a[0] == LIBERER:
                if self._lire(a[2]) == a[3]:
                    del self.d[a[2]]
                return 1
        raise ValueError(nom)


# Écrit la partie seulement si personne ne l'a changée entre-temps : deux coups ne peuvent pas s'écraser.
RANGER = """if (redis.call('GET', KEYS[1]) or '') ~= ARGV[1] then return 0 end
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[4])
redis.call('SET', KEYS[2], ARGV[3], 'EX', ARGV[4])
return 1"""
LIBERER = "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end return 0"
