"""Le jeu de la carte : seulement du Monte-Carlo, du premier pli au dernier.

1. Le devin reconstruit plusieurs répartitions complètes des cartes cachées (mains.py).
2. Dans chacune, on calcule exactement ce que rapporte chaque carte jouable si tous jouent ensuite au
   mieux (calcul.py).
3. On joue la carte qui rapporte le plus en moyenne. Si plusieurs se valent, celle qui renseigne le mieux le
   partenaire (mains.py).

Aucun réseau ne choisit de carte. Les vraies mains ne sont jamais vues.
"""
from __future__ import annotations

import numpy as np

from . import calcul, mains
from .cartes import BATTENT, R9, RD, RV, SUPERIEURES
from .donne import atout_annonce
from .regles import CAPOT, POINTS


def _marque(p0, p1, plis0, c, belotes) -> tuple[int, bool]:
    """(écart de marque Nord-Sud moins Est-Ouest, contrat réussi ?)."""
    att = c.preneur % 2
    pa, pd = (p0, p1) if att == 0 else (p1, p0)
    if c.valeur == CAPOT:
        ok = plis0 == (8 if att == 0 else 0)
    else:
        ok = pa + belotes[att] >= (82 if c.valeur == 80 else c.valeur)
    mise = c.valeur * c.multiplicateur
    r = pa + mise - pd if ok else -((250 if c.valeur == CAPOT else 160) + mise)
    r += belotes[att] - belotes[1 - att]
    return (r if att == 0 else -r), ok


def evaluer(o, H, camp: int) -> np.ndarray:
    """Pour chaque répartition H[k] et chaque carte jouable, si tous jouent au mieux ensuite :
    (gain, contrat réussi, points de cartes), vu de l'équipe `camp`. -> (répartitions, cartes, 3)."""
    c, n = o.contrat, len(o.cartes_jouees) % 4
    at, faits = c.atout, len(o.cartes_jouees) // 4
    dem = mc = jm = tot = 0
    for i, (j, k) in enumerate(o.cartes_jouees[len(o.cartes_jouees) - n :]):
        tot += POINTS[at][k]
        if i == 0:
            dem, mc, jm = k >> 3, k, j
        elif BATTENT[at][mc] >> k & 1:
            mc, jm = k, j
    cap = 3 if faits == 0 else 1 if o.plis[0] == faits else 2 if o.plis[0] == 0 else 0
    R = calcul.cartes(H, o.joueur, n, dem, mc, jm, tot, faits, cap, at, np.array(o.actions, np.int64))
    reste = 162 - sum(o.points)
    dites = [0, 0]
    for j, _ in o.belotes:
        dites[j % 2] += 20
    # Roi et dame d'atout tous deux en jeu : dans la même main, c'est une belote à venir.
    vues = o.main_initiale
    for _, k in o.cartes_jouees:
        vues |= 1 << k
    tombees = vues & ~o.main
    paire = 3 << 8 * at + RD if at < 4 and not o.belotes and not tombees >> 8 * at + RD & 3 else 0
    r = np.zeros((*R.shape, 3))
    for k, (h, v) in enumerate(zip(H, R)):
        b = list(dites)
        if paire:
            for s in range(4):
                if int(h[s]) & paire == paire:
                    b[s % 2] += 20
        for m, x in enumerate(v):
            x = int(x)
            if cap & 1 and x > reste:  # capot de Nord-Sud
                p0, p1, t0 = o.points[0] + x, o.points[1], 8
            elif cap & 2 and x == 0:
                p0, p1, t0 = o.points[0], o.points[1] + reste + 90, 0
            else:
                p0, p1, t0 = o.points[0] + x, o.points[1] + reste - x, 4
            g, ok = _marque(p0, p1, t0, c, b)
            r[k, m] = (g if camp == 0 else -g, ok, (p0, p1)[camp])
    return r


def etudier_carte(o, H: np.ndarray, arbre=None) -> dict[int, tuple]:
    """Le Monte-Carlo : sur plusieurs répartitions imaginées, ce que rapporte chaque carte si tous jouent
    au mieux ensuite. H : (K, 4) cartes restantes de chacun.
    -> {carte: (gain moyen, chance que le contrat passe, points moyens de mon équipe)}, vu du joueur.
    `arbre`, si c'est un dictionnaire, reçoit le détail de chaque répartition, pour l'affichage."""
    r = evaluer(o, H, o.joueur % 2)
    if arbre is not None:
        arbre.update(mondes=H, fois=np.ones(len(H), int), coups={c: r[:, m] for m, c in enumerate(o.actions)})
    return {int(k): tuple(map(float, x)) for k, x in zip(o.actions, r.mean(0))}


# Mesuré sur des milliers de décisions : ce que les répartitions annonçaient, et les contrats vraiment réussis.
# Le calcul suppose que tout le monde joue ensuite cartes ouvertes : en début de donne, il est trop sûr de lui.
# (pente, décalage) de la correction, du premier au dernier pli.
PRUDENCE = ((0.88, 0.01), (0.83, 0.07), (0.83, 0.07), (0.88, 0.08), (0.88, 0.08), (1.01, 0.23), (1.01, 0.23), (1.09, 0.34))


def chance(part: float, H: np.ndarray, jouees: int) -> float:
    """La part des mains imaginées par le devin où le contrat passe -> la chance qu'il passe vraiment."""
    if (H == H[0]).all():
        return part  # tout est connu : aucun doute
    n, (pente, decalage) = len(H), PRUDENCE[jouees // 4]
    z = pente * np.log((part * n + 0.5) / (n - part * n + 0.5)) + decalage
    return float(1 / (1 + np.exp(-z)))


def meilleure_carte(o, gains: dict[int, tuple]) -> list[int]:
    """Les cartes, de la meilleure à la moins bonne. À gain égal, on garde ses atouts, ses points et ses
    cartes fortes pour plus tard."""
    at = o.contrat.atout
    return sorted(gains, key=lambda c: (-round(gains[c][0], 6), at < 4 and c >> 3 == at, POINTS[at][c],
                                        -SUPERIEURES[at][c].bit_count(), c))


def mains_plausibles(o, H: np.ndarray) -> list[dict]:
    """Où sont les cartes, et les mains les plus plausibles de chacun, d'après les répartitions H (K, 4)."""
    poids = np.full(len(H), 1 / len(H))
    vues = o.main_initiale
    for _, k in o.cartes_jouees:
        vues |= 1 << k
    r = []
    for siege in ((o.joueur + k) % 4 for k in (2, 1, 3)):
        dites = [a for j, a in o.annonces if j == siege]
        m = H[:, siege, None].astype(np.int64) >> np.arange(32) & 1
        carte = poids @ m
        meilleures = {}
        note = np.where(m, np.log(np.maximum(carte, 1e-3)), np.log(np.maximum(1 - carte, 1e-3))).sum(1)
        for k in np.argsort(-note):
            meilleures.setdefault(int(H[k, siege]), None)
            if len(meilleures) == 3:
                break
        r.append({"siege": siege, "annonces": dites, "nombre": len(H),
                  "cartes": {k: round(float(carte[k]), 3) for k in range(32) if not vues >> k & 1},
                  "valet_neuf": {s: round(float(poids @ (m[:, 8 * s + RV] * m[:, 8 * s + R9])), 3)
                                 for s in dict.fromkeys(atout_annonce(a) for a in dites if a >= 3)
                                 if s < 4 and not vues >> 8 * s & (1 << RV | 1 << R9)},
                  "exemples": [[k for k in range(32) if x >> k & 1] for x in meilleures]})
    return r


def preparer() -> None:
    """Compile les calculs, pour que la première carte ne se fasse pas attendre."""
    calcul.preparer()
    mains.preparer()
