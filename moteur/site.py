"""Les demandes des joueurs. Chaque demande relit la partie, la change s'il le faut, et la range.

Personne ne fait tourner les agents en continu : c'est la page d'un joueur, en demandant des nouvelles, qui
donne la parole à l'agent dont c'est le tour. Si tout le monde ferme sa page, la partie attend."""
from __future__ import annotations

import base64
import hmac
import json
import re
import secrets
import time
import zlib

from .memoire import LIBERER, RANGER, Absente, Redis
from .reseau import Agents
from .salle import HOTE, INVITE, Refus, Salle

DUREE = 14 * 86400  # une partie oubliée s'efface au bout de deux semaines
PRESENCE = 45  # secondes sans nouvelles avant de dire qu'un joueur est parti
SALLE_VALIDE = re.compile(r"[A-Za-z0-9_-]{8,20}")
AGENTS = Agents()
_lues: dict = {}  # dernières parties lues par cette machine : (version, contenu)
_vus: dict = {}
_presents: dict = {}


class Erreur(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _plier(x) -> str:
    return base64.b64encode(zlib.compress(json.dumps(x, separators=(",", ":")).encode(), 6)).decode()


def _deplier(t):
    return json.loads(zlib.decompress(base64.b64decode(t)))


class Site:
    def __init__(self, redis=None):
        self.redis = redis

    def base(self):
        if self.redis is None:
            try:
                self.redis = Redis()
            except Absente:
                raise Erreur(503, "Il reste une étape : relier une base Upstash Redis à ce projet dans Vercel (onglet Storage), puis redéployer.")
        return self.redis

    # ------------------------------------------------------------- ranger, relire
    def _lire(self, nom, version=None):
        """-> (contenu, clés). `version`, si on la connaît déjà, évite de tout relire."""
        k = f"coinche:{nom}"
        if version is None:
            version = self.base()("GET", k + ":v")
        if version is None:
            raise Erreur(403, "Cette partie n'existe plus. Demande un nouveau lien, ou crée une partie.")
        vue = _lues.get(nom)
        if vue is None or vue[0] != version:
            t = self.base()("GET", k + ":e")
            if t is None:
                raise Erreur(403, "Cette partie n'existe plus.")
            x = _deplier(t)
            vue = (str(x["partie"]["version"]), x)  # la version écrite dedans, au cas où elle vient de changer
            if len(_lues) > 20:
                _lues.clear()
            _lues[nom] = vue
        return vue[1]

    def _ranger(self, nom, s: Salle, avant, cles) -> bool:
        s.version = (avant or 0) + 1
        x = {"partie": s.exporter(), "cles": cles}
        k = f"coinche:{nom}"
        for i, r in s.revues.items():
            self.base()("SET", f"{k}:r{i}", _plier(r), "EX", DUREE)
        s.revues = {}
        return bool(self.base()("EVAL", RANGER, 2, k + ":v", k + ":e", "" if avant is None else avant, s.version, _plier(x), DUREE))

    @staticmethod
    def _qui(x, cle):
        trouve = None
        for qui in (HOTE, INVITE):
            if hmac.compare_digest(cle.encode(), x["cles"][qui].encode()):
                trouve = qui
        if trouve is None:
            raise Erreur(403, "Ce lien n'est pas valable. Demande un nouveau lien.")
        return trouve

    # ------------------------------------------------------------------ demandes
    def demande(self, methode, r, q: dict, corps: dict, entete: str) -> dict:
        if methode == "POST" and r == "creer":
            return self.creer(corps)
        nom, _, cle = entete.partition(".")
        if not SALLE_VALIDE.fullmatch(nom) or not cle:
            raise Erreur(403, "Ce lien n'est pas complet. Ouvre le lien entier que tu as reçu.")
        if methode == "GET" and r == "etat":
            return self.etat(nom, cle, q.get("v", ""))
        if methode == "GET" and r == "revoir":
            self._qui(self._lire(nom), cle)
            t = self.base()("GET", f"coinche:{nom}:r{int(q['donne'])}")
            if t is None:
                raise Refus("On ne peut plus revoir cette donne.")
            return _deplier(t)
        if methode == "POST" and r in ("jouer", "coincher", "suivante", "nouvelle", "regler", "lien"):
            return self.agir(nom, cle, r, corps)
        raise Erreur(404, "Page inconnue.")

    def creer(self, d):
        s = Salle(AGENTS)
        s.nouvelle(d)
        nom = secrets.token_urlsafe(9)
        cles = {HOTE: secrets.token_urlsafe(18), INVITE: secrets.token_urlsafe(18)}
        self._ranger(nom, s, None, cles)
        return {"cle": f"{nom}.{cles[HOTE]}"}

    def agir(self, nom, cle, r, d):
        """Fait ce que demande un joueur, et lui rend tout de suite la nouvelle table."""
        # Cette machine connaît souvent déjà la partie : on essaie sans la relire. Si elle a changé, on relit.
        memoire = nom in _lues
        for essai in range(4):
            x = self._lire(nom, _lues[nom][0] if memoire and nom in _lues else None)
            try:
                qui, avant = self._qui(x, cle), x["partie"]["version"]
                s, cles = Salle.importer(AGENTS, x["partie"]), dict(x["cles"])
                self._faire(s, cles, qui, r, d)
            except (Refus, Erreur):
                if memoire:  # peut-être refusé à cause d'une partie dépassée
                    memoire = False
                    continue
                raise
            if self._ranger(nom, s, avant, cles):
                return self._vue(nom, s, qui, cles)
            memoire = False
        raise Refus("La table a changé entre-temps. Réessaie.")

    @staticmethod
    def _faire(s, cles, qui, r, d):
        if r in ("nouvelle", "regler", "lien") and qui != HOTE:
            raise Erreur(403, "Seul l'hôte peut faire ça.")
        s.a_l_agent()  # oublie les coinches à la volée proposées aux humains
        if r == "jouer":
            s.jouer(qui, d["place"], d["action"], d["coup"])
        elif r == "coincher":
            s.coincher(qui, d["place"], d["coup"])
        elif r == "suivante":
            s.suivante(qui)
        elif r == "nouvelle":
            s.nouvelle(d)
        elif r == "regler":
            s.regler(d)
        else:
            cles[INVITE] = secrets.token_urlsafe(18)

    @staticmethod
    def _marque(nom, s):
        p = _presents.get(nom, {})
        return f"{s.version}.{'h' if p.get(HOTE) else ''}{'i' if p.get(INVITE) else ''}"

    def _vue(self, nom, s, qui, cles):
        attend = s.a_l_agent()
        s.presents = {HOTE: False, INVITE: False, **_presents.get(nom, {}), qui: True}
        e = {**s.etat(qui), "marque": self._marque(nom, s), "agent_reflechit": bool(attend)}
        if qui == HOTE:
            e["cle_invite"], e["agents"] = f"{nom}.{cles[INVITE]}", AGENTS.noms()
        return e

    def etat(self, nom, cle, vu):
        redis, k = self.base(), f"coinche:{nom}"
        version, ph, pi = redis("MGET", k + ":v", k + ":p" + HOTE, k + ":p" + INVITE)
        x = self._lire(nom, version)
        qui = self._qui(x, cle)
        if time.time() - _vus.get((nom, qui), 0) > PRESENCE / 3 or (ph if qui == HOTE else pi) is None:
            redis("SET", f"{k}:p{qui}", 1, "EX", PRESENCE)
            _vus[nom, qui] = time.time()
        if len(_presents) > 50:
            _presents.clear()
        _presents[nom] = {HOTE: ph is not None or qui == HOTE, INVITE: pi is not None or qui == INVITE}
        s = Salle.importer(AGENTS, x["partie"])
        # L'agent ne réfléchit que si ce joueur a déjà tout vu : sinon on lui montre d'abord la table.
        if self._marque(nom, s) == vu:
            if not s.a_l_agent() or not self._agent(nom, s, x):
                if self._marque(nom, s) == vu:
                    return {"pareil": True, "agent": bool(s.a_l_agent())}
        return self._vue(nom, s, qui, x["cles"])

    def _agent(self, nom, s: Salle, x) -> bool:
        """Fait jouer l'agent dont c'est le tour, si personne ne s'en occupe déjà. -> la partie a-t-elle changé ?"""
        redis, verrou, moi = self.base(), f"coinche:{nom}:l", secrets.token_hex(8)
        if redis("SET", verrou, moi, "NX", "EX", 55) is None:
            return False
        try:
            avant = s.version
            place, volee, pense = s.reflechir()  # pendant ce temps, un humain peut coincher
            muet = volee and pense["action"] == 0
            attente = s.pas_avant - time.time()
            if attente > 0 and not muet:
                time.sleep(min(attente, 4))
            s.appliquer(place, volee, pense)
            if self._ranger(nom, s, avant, x["cles"]):
                return True
            y = self._lire(nom)  # la situation a changé entre-temps : on montre la nouvelle
            t = Salle.importer(AGENTS, y["partie"])
            s.__dict__.update(t.__dict__)
            return False
        finally:
            redis("EVAL", LIBERER, 1, verrou, moi)
