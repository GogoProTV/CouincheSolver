"""Cartes, couleurs, sièges, et tables précalculées.

Une carte est un entier 0..31 = couleur * 8 + rang.
Un ensemble de cartes (main, coups légaux) est un masque de 32 bits.
Tout le moteur travaille sur ces entiers ; le texte ne sert qu'à l'affichage.
"""
from __future__ import annotations

COULEURS = "PCKT"  # Pique, Coeur, Carreau (K), Trèfle
SYMBOLES = "♠♥♦♣"
RANGS = ("7", "8", "9", "10", "V", "D", "R", "A")
R7, R8, R9, R10, RV, RD, RR, RA = range(8)

# Atouts possibles d'un contrat : 0..3 = une couleur, 4 = Tout Atout, 5 = Sans Atout.
TA, SA = 4, 5
NOMS_ATOUT = ("P", "C", "K", "T", "TA", "SA")

# Sièges dans l'ordre du jeu (sens inverse des aiguilles d'une montre).
SUD, EST, NORD, OUEST = range(4)
JOUEURS = ("Sud", "Est", "Nord", "Ouest")
EQUIPES = ("Nord-Sud", "Est-Ouest")  # équipe = siège % 2

# Du plus faible au plus fort.
ORDRE_ATOUT = (R7, R8, RD, RR, R10, RA, R9, RV)
ORDRE_NORMAL = (R7, R8, R9, RV, RD, RR, R10, RA)

JEU_COMPLET = (1 << 32) - 1
MASQUE_COULEUR = tuple(0xFF << (8 * c) for c in range(4))


def est_atout(couleur: int, atout: int) -> bool:
    return atout == TA or atout == couleur


def _force(carte: int, atout: int) -> int:
    ordre = ORDRE_ATOUT if est_atout(carte >> 3, atout) else ORDRE_NORMAL
    return ordre.index(carte & 7)


# FORCE[atout][carte] : rang de la carte dans sa couleur, 0 (faible) à 7 (forte).
FORCE = tuple(tuple(_force(c, a) for c in range(32)) for a in range(6))

# SUPERIEURES[atout][carte] : cartes de la même couleur plus fortes que `carte`.
SUPERIEURES = tuple(
    tuple(
        sum(1 << d for d in range(32) if d >> 3 == c >> 3 and FORCE[a][d] > FORCE[a][c])
        for c in range(32)
    )
    for a in range(6)
)

# BATTENT[atout][carte] : cartes qui prennent la main si `carte` est maîtresse.
BATTENT = tuple(
    tuple(
        SUPERIEURES[a][c] | (MASQUE_COULEUR[a] if a < 4 and c >> 3 != a else 0)
        for c in range(32)
    )
    for a in range(6)
)


def masque(cartes) -> int:
    m = 0
    for c in cartes:
        m |= 1 << c
    return m


def liste(m: int) -> list[int]:
    """Cartes d'un masque, par numéro croissant."""
    r = []
    while m:
        bas = m & -m
        r.append(bas.bit_length() - 1)
        m ^= bas
    return r


def carte(texte: str) -> int:
    """'VC' -> valet de coeur, '10P' -> dix de pique."""
    t = texte.strip().upper()
    try:
        return COULEURS.index(t[-1]) * 8 + RANGS.index(t[:-1])
    except (ValueError, IndexError):
        raise ValueError(f"carte inconnue : {texte!r} (exemples : VC, 10P, AK)") from None


def cartes(texte: str) -> list[int]:
    return [carte(t) for t in texte.split()]


def nom(c: int) -> str:
    return RANGS[c & 7] + SYMBOLES[c >> 3]


def noms(m: int, atout: int = SA) -> str:
    """Main triée par couleur puis de la plus forte à la plus faible."""
    return " ".join(nom(c) for c in sorted(liste(m), key=lambda c: (c >> 3, -FORCE[atout][c])))
