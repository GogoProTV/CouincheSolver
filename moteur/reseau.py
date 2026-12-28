"""Les deux réseaux de l'agent, calculés avec numpy seulement. Mêmes résultats que dans l'application complète :
seul l'entraînement a besoin de PyTorch."""
from __future__ import annotations

import threading
import time
from pathlib import Path

import numpy as np

from .canon import bits, coder, permuter_action
from .donne import ENCHERES

POINTS = 100.0
VUES = [*range(32, 64), *range(384, 424), *range(448, 508), *range(512, 541), *range(576, 584)]
REPARTITIONS, MESSAGES = 64, 2.0  # les réglages d'origine de l'agent


def douce(q):
    """Softmax sur les trois joueurs cachés : (n, 3, 32) -> chances."""
    e = np.exp(q - q.max(1, keepdims=True))
    return e / e.sum(1, keepdims=True)


def entrees(mots, points):
    return np.concatenate([bits(mots).astype(np.float32), np.asarray(points, np.float32)], 1)


class Modele:
    def __init__(self, fichier: Path):
        with np.load(fichier) as z:
            self.w = {k: z[k].astype(np.float32) for k in z.files}

    def _ligne(self, nom, x):
        return x @ self.w[nom + ".weight"].T + self.w[nom + ".bias"]

    def _bloc(self, nom, x):
        x = self._ligne(nom + ".0", x)
        x = x - x.mean(-1, keepdims=True)
        x /= np.sqrt((x * x).mean(-1, keepdims=True) + 1e-5)
        return np.maximum(x * self.w[nom + ".1.weight"] + self.w[nom + ".1.bias"], 0)

    def deviner(self, x):
        """Où sont les cartes cachées -> (n, 3, 32), avant softmax."""
        q = self._ligne("croyance.1", self._bloc("croyance.0", self._bloc("devin.1", self._bloc("devin.0", x))))
        return np.where(x[:, 288:384].reshape(-1, 3, 32) > 0, q.reshape(-1, 3, 32), np.float32(-1e4))

    def annoncer(self, x, croy):
        """Points attendus pour chacune des 63 annonces."""
        possible = x[:, 288:384].reshape(-1, 3, 32) > 0
        e = np.concatenate([x[:, VUES], (douce(croy) * possible.any(1, keepdims=True)).reshape(len(x), -1)], 1)
        a = np.maximum(self._ligne("annonce.0", e), 0)
        return self._ligne("annonce.4", np.maximum(self._ligne("annonce.2", a), 0)) * POINTS


class Agent:
    """Une décision ne dépend que de l'Observation reçue."""

    def __init__(self, fichier: Path):
        from . import mains, montecarlo  # chargés seulement quand un agent réfléchit : c'est la partie longue
        self.mains, self.mc = mains, montecarlo
        self.modele, self.hasard, self.verrou = Modele(fichier), np.random.default_rng(), threading.Lock()

    def _coder(self, o):
        c = coder(o)
        return c[3], entrees(np.array([c[0]], np.uint32), np.array([c[1]], np.float32))

    def decider(self, o, nom="") -> dict:
        with self.verrou:
            return self._decider(o)

    def _decider(self, o):
        t0 = time.perf_counter()
        if len(o.actions) == 1:
            return {"phase": o.phase, "action": o.actions[0], "choix": [{"a": o.actions[0]}], "ms": 0}
        perm, x = self._coder(o)
        croy = self.modele.deviner(x)
        if o.phase == ENCHERES:
            v = self.modele.annoncer(x, croy)[0]
            g = sorted(((float(v[permuter_action(a, perm, True)]), -i, a) for i, a in enumerate(o.actions)), reverse=True)
            choix = [{"a": a, "gain": round(p, 1)} for p, _, a in g]
        else:
            n = REPARTITIONS // 2 if len(o.cartes_jouees) < 4 else REPARTITIONS
            (H,) = self.mains.imaginer(self.modele, [o], [perm], x, [n], self.hasard, croy)
            g = self.mc.etudier_carte(o, H)
            ordre = self.mc.meilleure_carte(o, g)
            pareilles = [c for c in ordre if g[c][0] >= g[ordre[0]][0] - MESSAGES - 1e-6][:4]
            if len(pareilles) > 1:  # la carte qui renseigne le mieux le partenaire
                (dit,) = self.mains.renseigner(self.modele, [(o, pareilles, H[:4])])
                c = max(dit, key=dit.get)
                ordre = [c, *(k for k in ordre if k != c)]
            choix = [{"a": c, "gain": round(g[c][0], 1), "chance": round(self.mc.chance(g[c][1], H, len(o.cartes_jouees)), 3),
                      "points": round(g[c][2], 1)} for c in ordre]
        return {"phase": o.phase, "action": choix[0]["a"], "choix": choix[:5], "ms": round(1000 * (time.perf_counter() - t0), 1)}

    def ranges(self, o, nom="") -> dict:
        """Ce que le devin pense de chaque main cachée."""
        with self.verrou:
            perm, x = self._coder(o)
            (H,) = self.mains.imaginer(self.modele, [o], [perm], x, [96], np.random.default_rng(len(o.cartes_jouees)))
        return {m["siege"]: {"cartes": m["cartes"], "mains": m["exemples"]} for m in self.mc.mains_plausibles(o, H)}


class Agents:
    """Les agents fournis avec le site (moteur/agents/*.npz), chargés au premier besoin."""
    DOSSIER = Path(__file__).with_name("agents")

    def __init__(self):
        self.prets, self.verrou = {}, threading.Lock()

    def noms(self):
        return sorted((f.stem for f in self.DOSSIER.glob("*.npz")), key=lambda n: (n != "agent", n))

    def _joueur(self, nom):
        noms = self.noms()
        nom = nom if nom in noms else noms[0]
        with self.verrou:
            if nom not in self.prets:
                self.prets[nom] = Agent(self.DOSSIER / f"{nom}.npz")
            return self.prets[nom]

    def decider(self, o, nom=""):
        return self._joueur(nom).decider(o)

    def ranges(self, o, nom=""):
        return self._joueur(nom).ranges(o)
