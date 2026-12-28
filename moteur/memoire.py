"""La mémoire partagée du site : une base Redis (Upstash), appelée par Internet. Vercel n'en garde aucune
lui-même, car chaque demande peut arriver sur une machine différente."""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.request


class Absente(Exception):
    pass


class Redis:
    def __init__(self):
        e = os.environ
        self.url = e.get("KV_REST_API_URL") or e.get("UPSTASH_REDIS_REST_URL")
        self.cle = e.get("KV_REST_API_TOKEN") or e.get("UPSTASH_REDIS_REST_TOKEN")
        if not self.url or not self.cle:
            raise Absente

    def __call__(self, *commande):
        r = urllib.request.Request(self.url, json.dumps([str(c) for c in commande]).encode(),
                                   {"Authorization": f"Bearer {self.cle}", "Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=10) as f:
            return json.load(f)["result"]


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
