"""Le calculateur : toutes les cartes connues, il trouve le meilleur résultat possible pour chaque camp.

Recherche exacte (alpha-bêta avec mémoire des positions), de la première à la dernière carte. Une donne
entière prend une vingtaine de millisecondes. Le Monte-Carlo de l'agent l'appelle sur plusieurs
répartitions imaginées des cartes cachées.
"""
from __future__ import annotations

import ctypes
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .cartes import BATTENT, SUPERIEURES
from .regles import POINTS

# Mémoire d'un fil de calcul, en un seul tableau : les 4 mains, les coups de chaque niveau, puis 131 072
# positions déjà résolues (clé, puis bornes et meilleur coup).
DEBUT = 8 + 32 * 16
TAILLE = DEBUT + 2 * (1 << 17)
_SUP = np.array(SUPERIEURES, np.int64)
_BAT = np.array(BATTENT, np.int64)
_PTS = np.array(POINTS, np.int64)
_FORCE = np.array([[8 - s.bit_count() for s in t] for t in SUPERIEURES], np.int64)
# _SOMME[atout, couleur, octet] : points d'un groupe de cartes d'une couleur
_SOMME = np.array([[[sum(POINTS[a][8 * s + r] for r in range(8) if o >> r & 1) for o in range(256)]
                    for s in range(4)] for a in range(6)], np.int64)


natif = ctypes.CDLL(str(Path(__file__).with_name("natif") / "calcul.so"))  # calcul.c, déjà compilé pour Linux
natif.cartes.argtypes = [ctypes.c_void_p, *[ctypes.c_longlong] * 9, ctypes.c_void_p, ctypes.c_longlong, ctypes.c_longlong,
                         ctypes.c_void_p, ctypes.c_void_p]
natif.cartes.restype = None
natif.placer.argtypes = [ctypes.c_void_p] * 4 + [ctypes.c_longlong, ctypes.c_void_p]
natif.preparer.argtypes = [ctypes.c_void_p] * 5
natif.preparer.restype = None


def _p(t):
    return t.ctypes.data


natif.preparer(*map(_p, (_SUP, _BAT, _PTS, _FORCE, _SOMME)))


def placer(P, reste, places, u):
    """Tire où vont toutes les cartes restantes. P : (n, 3, 32) ; reste : (n, 32) ; places : (n, 3) ; u : (n, 32) hasard.
    -> ((n, 32) joueur, ou -1 ; possible ?)."""
    P, reste, places, u = (np.ascontiguousarray(x, t) for x, t in ((P, np.float64), (reste, np.uint8), (places, np.int64), (u, np.float64)))
    qui = np.empty(reste.shape, np.int64)
    return qui, bool(natif.placer(_p(P), _p(reste), _p(places), _p(u), len(P), _p(qui)))


_fil = threading.local()
COEURS = os.cpu_count() or 2
FILS = min(12, COEURS if COEURS <= 2 else COEURS - 1)  # un coeur reste libre pour le reste de l'ordinateur
_equipe = ThreadPoolExecutor(FILS)


def _memoire():
    if not hasattr(_fil, "m"):
        _fil.n = 0
        _fil.m = np.zeros(TAILLE, np.int64)
    _fil.n = _fil.n % 60_000_000 + 1  # chaque répartition a son numéro : les positions ne se mélangent pas
    return _fil.n, _fil.m


def une(H, j, n, dem, mc, jm, tot, faits, cap, at, cand) -> np.ndarray:
    sel, m = _memoire()
    H, r = np.ascontiguousarray(H, np.int64), np.zeros(len(cand), np.int64)
    natif.cartes(_p(H), j, n, dem, mc, jm, tot, faits, cap, at, _p(cand), len(cand), sel, _p(m), _p(r))
    return r


_occupe = threading.local()  # vrai dans un fil déjà chargé d'une décision entière


def cartes(HH, *a) -> np.ndarray:
    """HH : (K, 4) cartes restantes de chacun. -> (K, nombre de cartes possibles)."""
    if a[6] >= 3 or FILS == 1 or getattr(_occupe, "oui", False):  # court, ou déjà réparti
        return np.array([une(H, *a) for H in HH])
    return np.array(list(_equipe.map(lambda H: une(H, *a), HH)))


def ensemble(f, demandes: list) -> list:
    """f(demande) pour chacune, réparties entre les coeurs : une décision entière par fil."""
    if len(demandes) < 2 or FILS == 1:
        return [f(d) for d in demandes]

    def seul(d):
        _occupe.oui = True
        try:
            return f(d)
        finally:
            _occupe.oui = False
    return list(_equipe.map(seul, demandes))
