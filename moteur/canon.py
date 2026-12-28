"""Canonisation des couleurs, et codage d'une observation pour le réseau.

Deux situations identiques à une couleur près donnent exactement la même entrée.
Contrat à la couleur : l'atout est la couleur 0. Les autres (ou toutes, pendant les
annonces, à Tout Atout et à Sans Atout) sont triées selon : main initiale, puis annonces,
puis cartes jouées. À égalité sur les trois, elles sont réellement interchangeables.
"""
from __future__ import annotations

import numpy as np

from .cartes import JEU_COMPLET
from .donne import COINCHE, ENCHERES, JEU, NB_ANNONCES, PASSE, SURCOINCHE, Observation

NB_MOTS_V1 = 19  # agents d'avant l'ordre des cartes jouées
NB_MOTS = NB_MOTS_V1 + 9  # mots de 32 bits
NB_ENTREES = NB_MOTS * 32 + 2
NB_ACTIONS = 32 + NB_ANNONCES  # cartes puis annonces
_FIN = (99,)


def permutation(o: Observation) -> tuple[int, ...]:
    """perm[vraie couleur] = couleur canonique."""
    annonces, jeu = ([[], [], [], []], [[], [], [], []])
    for i, (j, a) in enumerate(o.annonces):
        if a >= 3 and (a - 3) % 6 < 4:
            annonces[(a - 3) % 6].append((i, (j - o.joueur) % 4, (a - 3) // 6))
    for i, (j, c) in enumerate(o.cartes_jouees):
        jeu[c >> 3].append((i, (j - o.joueur) % 4, c & 7))
    atout = o.contrat.atout if o.phase == JEU else -1

    def cle(s):
        main = o.main_initiale >> 8 * s & 255
        return (s != atout, -main.bit_count(), -main, annonces[s] + [_FIN], jeu[s] + [_FIN])

    perm = [0] * 4
    for k, s in enumerate(sorted(range(4), key=cle)):
        perm[s] = k
    return tuple(perm)


def inverse(perm) -> tuple[int, ...]:
    r = [0] * 4
    for a, b in enumerate(perm):
        r[b] = a
    return tuple(r)


def permuter_masque(m: int, p) -> int:
    return ((m & 255) << 8 * p[0] | (m >> 8 & 255) << 8 * p[1]
            | (m >> 16 & 255) << 8 * p[2] | (m >> 24) << 8 * p[3])


def permuter_action(a: int, p, annonce: bool) -> int:
    if not annonce:
        return p[a >> 3] * 8 + (a & 7)
    if a < 3 or (a - 3) % 6 >= 4:
        return a
    return a - (a - 3) % 6 + p[(a - 3) % 6]


def coder(o: Observation):
    """-> (mots d'entrée, points, masque des actions légales, permutation)."""
    p, moi = permutation(o), o.joueur
    joue, pli = [0] * 4, [0] * 4
    for j, c in o.cartes_jouees:
        joue[(j - moi) % 4] |= 1 << c
    n = len(o.cartes_jouees)
    for j, c in o.cartes_jouees[n - n % 4 :]:
        pli[(j - moi) % 4] |= 1 << c
    inconnues = JEU_COMPLET & ~(o.main_initiale | joue[1] | joue[2] | joue[3])
    mots = [permuter_masque(m, p) for m in (
        o.main, o.main_initiale, *joue, *pli[1:],
        *(inconnues & ~o.exclues[(moi + k) % 4] for k in (1, 2, 3)))]

    # Historique complet des annonces. Chaque niveau n'est annoncé qu'une fois au plus, donc
    # « qui » et « quel atout » par niveau suffisent à reconstituer l'ordre et les passes.
    qui = quoi = passes = divers = 0
    for j, a in o.annonces:
        rel = (j - moi) % 4
        if a == PASSE:
            passes |= 1 << rel
        elif a == COINCHE:
            divers |= 1 << 25 + rel
        elif a == SURCOINCHE:
            passes |= 1 << 4 + rel
        else:
            passes = 0
            niveau, at = divmod(a - 3, 6)
            qui |= 1 << 4 * niveau + rel
            quoi |= 1 << 6 * niveau + (p[at] if at < 4 else at)
    c = o.contrat
    if c is not None:
        divers |= 1 << (0 if c.atout < 4 else c.atout - 3)
        divers |= 1 << 3 + (c.preneur - moi) % 4
        divers |= 1 << 7 + (c.multiplicateur >> 1)
        divers |= 1 << 10 + (9 if c.valeur == 250 else (c.valeur - 80) // 10)
    if o.phase == ENCHERES and o.actions == (PASSE, COINCHE):
        divers |= 1 << 20
    divers |= 1 << 21 + (o.donneur - moi) % 4
    if o.phase == JEU:
        divers |= 1 << 29
    suite = 0
    for j, s in o.belotes:
        suite |= 1 << 4 * ((j - moi) % 4) + p[s]
    suite |= 1 << 16 + min(n // 4, 7)
    suite |= 1 << 24 + min(o.plis[moi % 2], 7)
    mots += [qui & 0xFFFFFFFF, qui >> 32, quoi & 0xFFFFFFFF, quoi >> 32, divers, suite, passes]

    # Ordre des cartes jouées : celles de chacun des 8 plis, puis celles qui ont entamé. Avec
    # « qui a joué quoi », cela redonne toute la suite du jeu, sans rien en conclure à sa place.
    plis = [0] * 9
    for i, (_, k) in enumerate(o.cartes_jouees):
        plis[i // 4] |= 1 << k
        if i % 4 == 0:
            plis[8] |= 1 << k
    mots += [permuter_masque(m, p) for m in plis]

    legal = 0
    if o.phase == JEU:
        for a in o.actions:
            legal |= 1 << permuter_action(a, p, False)
    else:
        for a in o.actions:
            legal |= 1 << 32 + permuter_action(a, p, True)
    masque = [legal & 0xFFFFFFFF, legal >> 32 & 0xFFFFFFFF, legal >> 64]
    return mots, (o.points[moi % 2] / 162, o.points[1 - moi % 2] / 162), masque, p


def bits(mots) -> np.ndarray:
    """Tableau (n, k) de mots de 32 bits -> (n, 32 k) de 0 et de 1."""
    m = np.ascontiguousarray(mots, dtype="<u4")
    return np.unpackbits(m.view(np.uint8), axis=-1, bitorder="little")
