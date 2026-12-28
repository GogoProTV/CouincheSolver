"""Le paquet (ramassage, coupe, distribution) et l'enchaînement des donnes."""
from __future__ import annotations

import random

from .donne import Donne, Resultat
from .regles import CIBLE


def couper(paquet: list[int], position: int) -> list[int]:
    if not 3 <= position <= len(paquet) - 3:
        raise ValueError("la coupe laisse au moins 3 cartes de chaque côté")
    return paquet[position:] + paquet[:position]


def distribuer(paquet: list[int], donneur: int) -> list[list[int]]:
    """3-2-3 en commençant à droite du donneur. Renvoie les mains par siège."""
    mains: list[list[int]] = [[], [], [], []]
    i = 0
    for n in (3, 2, 3):
        for k in range(1, 5):
            mains[(donneur + k) % 4].extend(paquet[i : i + n])
            i += n
    return mains


def ramasser(donne: Donne, distribution: list[list[int]], premiere_equipe: int) -> list[int]:
    """Paquet reconstitué, sans mélange.

    Chaque équipe empile ses plis dans l'ordre ; la pile de `premiere_equipe` est
    posée devant l'autre. Si tout le monde a passé, on empile les quatre mains.
    """
    if not donne.gagnants:
        return [c for k in range(1, 5) for c in distribution[(donne.donneur + k) % 4]]
    piles: list[list[int]] = [[], []]
    for i, g in enumerate(donne.gagnants):
        piles[g % 2].extend(c for _, c in donne.jouees[4 * i : 4 * i + 4])
    return piles[premiere_equipe] + piles[1 - premiere_equipe]


class Partie:
    """Suite de donnes jusqu'à la cible. Le paquet n'est mélangé qu'une fois, au début.

    Usage :
        partie = Partie(graine=1)
        while not partie.finie:
            donne = partie.nouvelle_donne()
            ... jouer la donne jusqu'au bout ...
            partie.terminer(donne)
    """

    def __init__(self, graine: int | None = None, donneur: int | None = None, cible: int = CIBLE):
        self.cible = cible
        self.hasard = random.Random(graine)
        self.paquet = list(range(32))
        self.hasard.shuffle(self.paquet)
        self.donneur = self.hasard.randrange(4) if donneur is None else donneur
        self.scores = [0, 0]
        self.historique: list[Resultat] = []
        self._en_cours: Donne | None = None
        self._distribution: list[list[int]] = []

    def nouvelle_donne(self) -> Donne:
        if self._en_cours is not None:
            raise ValueError("terminer d'abord la donne en cours")
        self.paquet = couper(self.paquet, self.hasard.randint(3, 29))
        self._distribution = distribuer(self.paquet, self.donneur)
        self._en_cours = Donne(self._distribution, self.donneur, self.scores)
        return self._en_cours

    def terminer(self, donne: Donne) -> Resultat:
        if donne is not self._en_cours:
            raise ValueError("cette donne n'est pas la donne en cours")
        r = donne.resultat()
        self.scores[0] += r.marque[0]
        self.scores[1] += r.marque[1]
        self.historique.append(r)
        self.paquet = ramasser(donne, self._distribution, self.hasard.randrange(2))
        self.donneur = (self.donneur + 1) % 4
        self._en_cours = None
        return r

    @property
    def gagnant(self) -> int | None:
        """0 = Nord-Sud, 1 = Est-Ouest, None = partie en cours. Égalité : donne de plus."""
        a, b = self.scores
        if max(a, b) < self.cible or a == b:
            return None
        return 0 if a > b else 1

    @property
    def finie(self) -> bool:
        return self.gagnant is not None
