"""Le calculateur : toutes les cartes connues, il trouve le meilleur résultat possible pour chaque camp.

Recherche exacte (alpha-bêta avec mémoire des positions), de la première à la dernière carte. Une donne
entière prend une vingtaine de millisecondes. Le Monte-Carlo de l'agent l'appelle sur plusieurs
répartitions imaginées des cartes cachées.
"""
from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from numba import njit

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
_BIT = np.zeros(65536, np.int64)  # numéro du bit le plus bas
for _i in range(1, 65536):
    _BIT[_i] = (_i & -_i).bit_length() - 1
# _SOMME[atout, couleur, octet] : points d'un groupe de cartes d'une couleur
_SOMME = np.array([[[sum(POINTS[a][8 * s + r] for r in range(8) if o >> r & 1) for o in range(256)]
                    for s in range(4)] for a in range(6)], np.int64)


@njit(nogil=True, inline="always")
def _bas(x):
    return _BIT[x & 65535] if x & 65535 else 16 + _BIT[x >> 16]


@njit(nogil=True)
def _res(j, n, dem, mc, jm, tot, faits, cap, a, b, at, sel, M):
    """Points de cartes que Nord-Sud fera encore, dix de der et capot compris, si tous jouent au mieux.
    cap : 1 si Nord-Sud peut encore faire capot, 2 pour Est-Ouest, 3 pour les deux, 0 sinon."""
    case, hint, lo, hi = -1, -1, 0, 0
    cle = np.int64(0)
    if n == 0:
        if faits == 8:
            return 0
        r = M[0] | M[1] | M[2] | M[3]
        hi = 10 + (90 if cap & 1 else 0)
        for s in range(4):
            hi += _SOMME[at, s, r >> 8 * s & 255]
        if hi <= a:
            return hi
        if b <= 0:
            return 0
        if faits < 7:
            cle = r | j << 32 | cap << 34 | sel << 36
            z = np.uint64(cle) * np.uint64(0x9E3779B97F4A7C15)
            case = DEBUT + 2 * np.int64(z >> np.uint64(47))
            if M[case] == cle:
                x = M[case + 1]
                lo, hi, hint = x & 511, x >> 9 & 511, x >> 18
                if lo >= b or lo == hi:
                    return lo
                if hi <= a:
                    return hi
                a, b = max(a, lo), min(b, hi)
    a0, b0 = a, b
    # ---------------------------------------------------------- coups permis
    m = M[j]
    leg = m
    if n:
        f = m & 255 << 8 * dem
        if f:
            leg = f
            if at == 4 or at == dem:
                h = f & _SUP[at, mc]
                if h:
                    leg = h
        elif at < 4 and (jm - j) & 3 != 2:
            t = m & 255 << 8 * at
            if t:
                if mc >> 3 == at:
                    h = t & _SUP[at, mc]
                    if h:
                        leg = h
                else:
                    leg = t
    autres = M[(j + 1) & 3] | M[(j + 2) & 3] | M[(j + 3) & 3]
    ami = n > 0 and (jm - j) & 3 == 2
    p = 8 + 16 * (4 * faits + n)  # place des coups de ce niveau
    N = 0
    x = leg
    while x:
        c = _bas(x)
        x &= x - 1
        # Deux cartes qui se suivent et valent autant : une seule suffit.
        double = False
        for i in range(N):
            d = M[p + i]
            if d >> 3 == c >> 3 and _PTS[at, d] == _PTS[at, c]:
                entre = (_SUP[at, c] ^ _SUP[at, d]) & ~(1 << c | 1 << d)
                if not entre & autres and not (n and entre >> mc & 1):
                    double = True
                    break
        if double:
            continue
        gagne = n == 0 or _BAT[at, mc] >> c & 1
        q = _PTS[at, c]
        if n == 0:
            q = 60 + q + (8 if c >> 3 == at else 0) if not _SUP[at, c] & autres else -q
        elif gagne:
            sur = True
            for y in range(n + 1, 4):
                k = (j + y - n) & 3
                if (k - j) & 1 and M[k] & _BAT[at, c]:
                    sur = False
            q = 50 + q if sur else 10 - q - _FORCE[at, c]
            if ami:
                q -= 20
        else:
            q = 20 + q if ami else -q - (5 if c >> 3 == at else 0)
        if c == hint:
            q = 1000
        i = N
        N += 1
        while i > 0 and M[p + 8 + i - 1] < q:
            M[p + 8 + i], M[p + i] = M[p + 8 + i - 1], M[p + i - 1]
            i -= 1
        M[p + 8 + i], M[p + i] = q, c
    # ------------------------------------------------------------- recherche
    ns = j & 1 == 0
    best, coup = (-9999 if ns else 9999), -1
    for i in range(N):
        c = M[p + i]
        M[j] ^= 1 << c
        if n == 0 or _BAT[at, mc] >> c & 1:
            nm, nj = c, j
        else:
            nm, nj = mc, jm
        t = tot + _PTS[at, c]
        if n < 3:
            v = _res((j + 1) & 3, n + 1, dem if n else c >> 3, nm, nj, t, faits, cap, a, b, at, sel, M)
        else:
            nc = cap & (2 if nj & 1 else 1)
            if faits == 7:
                t += 100 if nc else 10
            g = 0 if nj & 1 else t
            v = g + _res(nj, 0, 0, 0, 0, 0, faits + 1, nc, a - g, b - g, at, sel, M)
        M[j] ^= 1 << c
        if ns:
            if v > best:
                best, coup = v, c
            a = max(a, v)
        else:
            if v < best:
                best, coup = v, c
            b = min(b, v)
        if a >= b:
            break
    if case >= 0:
        if M[case] != cle:
            lo, hi = 0, 400
        if best <= a0:
            hi = min(hi, best)
        elif best >= b0:
            lo = max(lo, best)
        else:
            lo = hi = best
        M[case], M[case + 1] = cle, lo | hi << 9 | coup << 18
    return best


@njit(nogil=True)
def _apres(j, n, dem, mc, jm, tot, faits, cap, c, a, b, at, sel, M):
    """Points de Nord-Sud si j joue c, cherchés entre a et b."""
    if n == 0 or _BAT[at, mc] >> c & 1:
        nm, nj = c, j
    else:
        nm, nj = mc, jm
    t = tot + _PTS[at, c]
    if n < 3:
        return _res((j + 1) & 3, n + 1, dem if n else c >> 3, nm, nj, t, faits, cap, a, b, at, sel, M)
    nc = cap & (2 if nj & 1 else 1)
    if faits == 7:
        t += 100 if nc else 10
    g = 0 if nj & 1 else t
    return g + _res(nj, 0, 0, 0, 0, 0, faits + 1, nc, a - g, b - g, at, sel, M)


@njit(nogil=True)
def _cartes(H0, j, n, dem, mc, jm, tot, faits, cap, at, cand, sel, M):
    """Pour chaque carte possible, points que Nord-Sud fera encore, pli en cours compris."""
    r = np.zeros(len(cand), np.int64)
    M[0], M[1], M[2], M[3] = H0[0], H0[1], H0[2], H0[3]
    autres = M[(j + 1) & 3] | M[(j + 2) & 3] | M[(j + 3) & 3]
    g = -1
    for i in range(len(cand)):
        c = cand[i]
        # Deux cartes qui se suivent et valent autant donnent le même résultat.
        pareille = -1
        for k in range(i):
            d = cand[k]
            if d >> 3 == c >> 3 and _PTS[at, d] == _PTS[at, c]:
                entre = (_SUP[at, c] ^ _SUP[at, d]) & ~(1 << c | 1 << d)
                if not entre & autres and not (n and entre >> mc & 1):
                    pareille = k
                    break
        if pareille >= 0:
            r[i] = r[pareille]
            continue
        M[j] ^= 1 << c
        # On devine le résultat, puis on vérifie « au moins » et « au plus » : deux questions fermées
        # vont bien plus vite qu'une question ouverte, et la mémoire des positions sert de l'une à l'autre.
        lo, hi = 0, 400
        if g < 0:
            g = tot + 60
        while lo < hi:
            b = g + 1 if g == lo else g
            v = _apres(j, n, dem, mc, jm, tot, faits, cap, c, b - 1, b, at, sel, M)
            if v < b:
                hi = v
            else:
                lo = v
            g = v
        r[i] = g = lo
        M[j] ^= 1 << c
    return r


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
    return _cartes(np.asarray(H, np.int64), j, n, dem, mc, jm, tot, faits, cap, at, cand, sel, m)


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


def preparer() -> None:
    """Compile le calculateur (quelques secondes, une fois par lancement)."""
    une([1, 2, 4, 8], 0, 0, 0, 0, 0, 0, 7, 0, 0, np.array([0], np.int64))
