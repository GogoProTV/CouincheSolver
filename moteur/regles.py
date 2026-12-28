"""Les règles de la table. Elles sont fixes : ce ne sont pas des options.

- Fournir la couleur ; à l'atout, monter si possible.
- Couper si on ne peut pas fournir et que le partenaire n'est pas maître ; surcouper si possible.
- Sans atout supérieur à mettre, on est libre : sous-couper ou se défausser (« pisser »).
- Le premier contrat (annonce 80) demande 82 points ; ensuite 90, 100... 160, puis capot.
- Le contrat est validé après quatre passes de suite : après l'annonce, les trois autres puis le preneur
  lui-même, qui peut donc encore monter. Quatre passes sans annonce : on redonne.
- La belote est ajoutée aux points du preneur AVANT de vérifier le contrat. Elle n'existe qu'à la couleur :
  ni annonce ni points à Tout Atout et à Sans Atout.
- La coinche multiplie le contrat seulement. Elle peut être dite à la volée.
- Les scores ne sont jamais arrondis.
"""
from __future__ import annotations

from .cartes import R9, R10, RA, RD, RR, RV, est_atout

SEUIL_80 = 82
DIX_DE_DER = 10
PRIME_CAPOT = 100  # remplace le dix de der quand une équipe fait les 8 plis
CAPOT = 250  # valeur du contrat capot
BELOTE = 20
CIBLE = 2000


def _valeurs(v, n, a, d, r, q) -> tuple[int, ...]:
    t = [0] * 8
    for rang, points in ((RV, v), (R9, n), (RA, a), (R10, d), (RR, r), (RD, q)):
        t[rang] = points
    return tuple(t)


VALEURS_ATOUT = _valeurs(v=20, n=14, a=11, d=10, r=4, q=3)
VALEURS_NORMAL = _valeurs(v=2, n=0, a=11, d=10, r=4, q=3)
VALEURS_SA = _valeurs(v=2, n=0, a=19, d=10, r=4, q=3)
VALEURS_TA = _valeurs(v=14, n=9, a=6, d=5, r=3, q=1)


def _points(c: int, atout: int) -> int:
    if atout == 4:
        return VALEURS_TA[c & 7]
    if atout == 5:
        return VALEURS_SA[c & 7]
    return (VALEURS_ATOUT if est_atout(c >> 3, atout) else VALEURS_NORMAL)[c & 7]


# POINTS[atout][carte], pour les 6 types de contrat. Chaque ligne totalise 152.
POINTS = tuple(tuple(_points(c, a) for c in range(32)) for a in range(6))
