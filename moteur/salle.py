"""La salle : une partie entre des humains et des agents, et ce que chacun a le droit d'en voir."""
from __future__ import annotations

import threading
import time

from .cartes import liste
from .donne import COINCHE, ENCHERES, FINIE, PASSE, SURCOINCHE, Donne
from .partie import Partie

HOTE, INVITE, AGENT = "hote", "invite", "agent"
# Qui tient chaque place, dans l'ordre Sud, Est, Nord, Ouest.
MODES = {
    "ensemble": (HOTE, AGENT, INVITE, AGENT),
    "deux-mains": (HOTE, AGENT, HOTE, AGENT),
    "face-a-face": (HOTE, INVITE, AGENT, AGENT),
    "seul": (HOTE, AGENT, AGENT, AGENT),
}
REFLEXIONS = ("prudent", "tout", "fin")
VITESSES = {"lente": 1.8, "normale": 1.0, "rapide": 0.45}
NOUVELLE = {"mode": "ensemble", "noms": {HOTE: "Joueur 1", INVITE: "Hugo"}, "reflexions": "prudent", "vitesse": "normale", "agent": ""}


class Refus(ValueError):
    """Une demande impossible, avec un message à montrer au joueur."""


def valider(d: dict, avant: dict) -> dict:
    r = {**avant, "noms": dict(avant["noms"])}
    for cle, permis in (("mode", MODES), ("reflexions", REFLEXIONS), ("vitesse", VITESSES)):
        if cle in d:
            if not isinstance(d[cle], str) or d[cle] not in permis:
                raise Refus("Réglage inconnu.")
            r[cle] = d[cle]
    if "agent" in d:
        if not isinstance(d["agent"], str) or len(d["agent"]) > 40:
            raise Refus("Agent inconnu.")
        r["agent"] = d["agent"]
    noms = d.get("noms", {})
    if not isinstance(noms, dict):
        raise Refus("Nom invalide.")
    for k in (HOTE, INVITE):
        if k in noms:
            n = " ".join(str(noms[k]).split())[:16]
            r["noms"][k] = n or NOUVELLE["noms"][k]
    return r


class Salle:
    def __init__(self, agent):
        self.agent = agent
        self.v = threading.RLock()
        self.version = 0
        self.presents = {HOTE: False, INVITE: False}
        self.reglages = dict(NOUVELLE)
        self.revues = {}  # donnes finies pendant cette demande, à ranger à part

    # ----------------------------------------------------------- vie de la partie
    def _partie(self):
        self.partie = Partie()
        self.finies = []  # donnes terminées : pour l'ardoise et pour revoir le jeu
        self._donne()

    def _donne(self):
        self.d = self.partie.nouvelle_donne()
        self._raz()

    def _raz(self):
        self.actes = []  # (place, action, à la volée ?)
        self.etapes = [self._photo(None, None)]
        self.pas_avant = time.time() + self._delai(1.0)
        self.resultat = None

    def _delai(self, x):
        return x * VITESSES[self.reglages["vitesse"]]

    def role(self, place):
        return MODES[self.reglages["mode"]][place]

    def places(self, qui):
        return [s for s in range(4) if self.role(s) == qui]

    def nom(self, place):
        r = self.role(place)
        if r != AGENT:
            if self.reglages["mode"] == "deux-mains" and place == 2:  # il joue aussi à la place de l'invité
                r = INVITE
            return self.reglages["noms"][r]
        return f"Agent {self.places(AGENT).index(place) + 1}"

    def _change(self):
        self.version += 1

    def _photo(self, acte, pense) -> dict:
        """L'état public après une action, et ce que chaque agent pense alors des mains cachées."""
        d = self.d
        r = {"acte": acte, "pense": pense, "points": list(d.points), "plis": list(d.plis),
             "contrat": self._contrat(), "phase": d.phase, "tour": d.tour, "ranges": {}}
        if d.phase != FINIE:
            for s in self.places(AGENT):
                r["ranges"][s] = self.agent.ranges(d.observation(s), self.reglages["agent"])
        return r

    def _contrat(self):
        c = self.d.contrat
        return c and [c.valeur, c.atout, c.preneur, c.multiplicateur]

    def _agir(self, place, action, pense=None):
        """Applique une action permise, d'où qu'elle vienne. Le verrou est tenu."""
        d = self.d
        volee = d.phase == ENCHERES and place != d.tour
        if action in (COINCHE, SURCOINCHE) and d.phase == ENCHERES:
            d.coincher(place)
        else:
            d.sonde = None
            d.jouer(action)
        self.actes.append((place, action, volee))
        self.etapes.append(self._photo([place, action, volee], pense))
        fin_pli = d.phase != ENCHERES and d.jouees and d.nb_pli == 0
        self.pas_avant = time.time() + self._delai(2.0 if fin_pli else 1.1 if d.phase == ENCHERES else 0.8)
        if d.phase == FINIE:
            self.resultat = r = self.partie.terminer(d)
            self.finies.append({"contrat": self._contrat(), "reussi": r.reussi, "points": r.points, "belotes": r.belotes,
                                "marque": r.marque, "scores": list(self.partie.scores), "donneur": d.donneur,
                                "mains": [liste(m) for m in d.mains_initiales], "etapes": self.etapes})
            self.revues[len(self.finies) - 1] = self._revue(len(self.finies) - 1)
            self.finies[-1]["etapes"] = []
        self._change()

    def a_l_agent(self):
        """La place de l'agent qui doit parler ou jouer, avec « à la volée ? », ou None si c'est à un humain."""
        d = self.d
        while d.phase != FINIE:
            place, volee = d.decideur()
            if self.role(place) == AGENT:
                return place, volee
            if not volee:
                return None
            d.sonde = None  # un humain coinche à la volée quand il veut, avec son bouton
        return None

    def reflechir(self):
        """Ce que l'agent décide. Rien ne change encore."""
        place, volee = self.a_l_agent()
        return place, volee, self.agent.decider(self.d.observation(place), self.reglages["agent"])

    def appliquer(self, place, volee, pense):
        if volee and pense["action"] == PASSE:  # il ne dit rien : personne n'en sait rien
            self.d.sonde = None
        else:
            self._agir(place, pense["action"], pense)

    # ------------------------------------------------------- demandes des joueurs
    def _place(self, qui, place):
        if not isinstance(place, int) or isinstance(place, bool) or place not in self.places(qui):
            raise Refus("Ce n'est pas ta place.")
        return place

    def jouer(self, qui, place, action, coup):
        with self.v:
            self._place(qui, place)
            if coup != len(self.actes):
                raise Refus("La table a changé entre-temps.")
            if self.d.phase == FINIE or self.d.tour != place:
                raise Refus("Ce n'est pas ton tour.")
            if not isinstance(action, int) or isinstance(action, bool) or action not in self.d.actions():
                raise Refus("Ce coup n'est pas permis.")
            self._agir(place, action)

    def coincher(self, qui, place, coup):
        with self.v:
            self._place(qui, place)
            if coup != len(self.actes) or not self.d.peut_coincher(place):
                raise Refus("Trop tard pour coincher.")
            self._agir(place, COINCHE if self.d.contrat.multiplicateur == 1 else SURCOINCHE)

    def suivante(self, qui):
        with self.v:
            if not self.places(qui):
                raise Refus("Tu ne joues pas dans cette partie.")
            if self.d.phase != FINIE or self.partie.finie:
                return
            self._donne()
            self._change()

    def nouvelle(self, d: dict):
        with self.v:
            self.reglages = valider(d, self.reglages)
            self._partie()
            self._change()

    def regler(self, d: dict):
        """Ce qui peut changer en cours de partie : tout, sauf les places."""
        with self.v:
            self.reglages = valider({k: v for k, v in d.items() if k != "mode"}, self.reglages)
            self._change()

    # --------------------------------------------------------- ce que chacun voit
    def etat(self, qui) -> dict:
        """L'état vu par un joueur. Les cartes des autres n'y sont JAMAIS avant la fin de la donne."""
        with self.v:
            d, moi = self.d, self.places(qui)
            finie = d.phase == FINIE
            n = len(d.jouees)
            debut = n - n % 4 if n % 4 or n == 0 or finie else n - 4  # un pli fini reste visible jusqu'au suivant
            r = {
                "version": self.version, "coup": len(self.actes), "qui": qui, "places": moi,
                "noms": [self.nom(s) for s in range(4)], "roles": [self.role(s) for s in range(4)],
                "reglages": self.reglages, "invite_present": self.presents[INVITE],
                "hote_present": self.presents[HOTE],
                "numero": len(self.finies) + (not finie), "cible": self.partie.cible, "scores": list(self.partie.scores),
                "gagnant": self.partie.gagnant,
                "ardoise": [{k: x[k] for k in ("contrat", "reussi", "marque")} for x in self.finies],
                "donneur": d.donneur, "phase": d.phase, "tour": None if finie else d.tour,
                "annonces": [[p, a, v] for p, a, v in self.actes if a < 63][: len(d.annonces)],
                "contrat": self._contrat(), "points": list(d.points), "plis": list(d.plis),
                "belotes": [p for p, _ in d.belotes],
                "mains": {s: liste(d.mains[s]) for s in moi}, "restent": [m.bit_count() for m in d.mains],
                "table": [list(x) for x in d.jouees[debut:]] if not finie else [],
                "maitre": d.joueur_maitre if n % 4 else d.gagnants[-1] if d.gagnants else None,
                "dernier": [list(x) for x in d.jouees[max(0, debut - 4) : debut]] if not finie else [],
                "actions": {s: d.actions() for s in moi if not finie and d.tour == s},
                "coinche": [s for s in moi if d.peut_coincher(s)],
            }
            if finie:
                f = self.finies[-1]
                r["resultat"] = {k: f[k] for k in ("contrat", "reussi", "points", "belotes", "marque")}
                r["mains_completes"] = f["mains"]
            r["ranges"], r["pense"] = self._montrer(moi)
            return r

    def _montrer(self, moi):
        """Les réflexions visibles pendant la donne, selon le réglage choisi.

        prudent : chaque joueur voit ce que les agents pensent de SES cartes. Cela ne dévoile rien.
        tout : les ranges entières et les calculs. Une carte absente d'une range est chez cet agent."""
        d, mode = self.d, self.reglages["reflexions"]
        if d.phase == FINIE or mode == "fin":
            return {}, None
        rg = self.etapes[-1]["ranges"]
        if mode == "tout":
            humains = [s for s in range(4) if self.role(s) != AGENT]
            pense = next(([e["acte"][0], e["acte"][1], e["pense"]] for e in reversed(self.etapes) if e["pense"]), None)
            return {a: {s: rg[a][s] for s in humains} for a in rg}, pense
        return {a: {s: {"cartes": {c: rg[a][s]["cartes"][c] for c in liste(d.mains[s]) if c in rg[a][s]["cartes"]}}
                    for s in moi} for a in rg}, None

    def _revue(self, k) -> dict:
        """Une donne terminée, cartes ouvertes, avec toutes les réflexions."""
        return {**self.finies[k], "numero": k + 1, "noms": [self.nom(s) for s in range(4)],
                "roles": [self.role(s) for s in range(4)]}

    # ------------------------------------------- pour ranger la partie, et la reprendre
    def exporter(self) -> dict:
        d, p = self.d, self.partie
        return {"version": self.version, "reglages": self.reglages, "scores": p.scores, "donneur": p.donneur, "paquet": p.paquet,
                "finies": self.finies, "resultat": self.resultat is not None, "pas_avant": self.pas_avant,
                "donne": {"mains": [liste(m) for m in d.mains_initiales], "donneur": d.donneur, "scores": d.scores_partie,
                          "actes": self.actes, "sonde": d.sonde, "etapes": self.etapes}}

    @classmethod
    def importer(cls, agent, x) -> "Salle":
        s, y = cls(agent), x["donne"]
        s.version, s.reglages, s.finies, s.pas_avant = x["version"], x["reglages"], list(x["finies"]), x["pas_avant"]
        p = s.partie = Partie()
        p.scores, p.donneur, p.paquet = list(x["scores"]), x["donneur"], list(x["paquet"])
        d = s.d = Donne(y["mains"], y["donneur"], y["scores"])
        s.actes = [tuple(a) for a in y["actes"]]
        for place, action, _ in s.actes:
            d.sonde = None
            d.coincher(place) if d.phase == ENCHERES and action in (COINCHE, SURCOINCHE) else d.jouer(action)
        d.sonde = y["sonde"]
        s.etapes = [{**e, "ranges": _nombres(e["ranges"])} for e in y["etapes"]]
        s.resultat = True if x["resultat"] else None
        if d.phase != FINIE:
            p._en_cours, p._distribution = d, y["mains"]
        return s


def _nombres(r) -> dict:
    """JSON écrit les numéros comme du texte : on les rend nombres."""
    return {int(a): {int(s): {"cartes": {int(c): v for c, v in x["cartes"].items()}, "mains": x["mains"]}
                     for s, x in b.items()} for a, b in r.items()}
