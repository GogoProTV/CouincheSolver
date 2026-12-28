"""Une donne : enchères, jeu de la carte, marque.

Actions d'enchère (63) : 0 = passe, 1 = coinche, 2 = surcoinche,
puis 3 + 6 * niveau + atout, niveau 0..8 = 80..160 et 9 = capot.
Actions de jeu : le numéro de la carte, 0..31.
"""
from __future__ import annotations

from dataclasses import dataclass

from .cartes import (BATTENT, JEU_COMPLET, JOUEURS, MASQUE_COULEUR, NOMS_ATOUT, RD, RR,
                     SUPERIEURES, SYMBOLES, TA, liste, masque)
from .regles import BELOTE, CAPOT, DIX_DE_DER, POINTS, PRIME_CAPOT, SEUIL_80

PASSE, COINCHE, SURCOINCHE = 0, 1, 2
NB_ANNONCES = 63
ENCHERES, JEU, FINIE = "encheres", "jeu", "finie"


def annonce(valeur: int | str, atout: int) -> int:
    valeurs = (*range(80, 170, 10), CAPOT)
    valeur = CAPOT if valeur == "capot" else valeur
    if valeur not in valeurs or not 0 <= atout <= 5:
        raise ValueError(f"annonce impossible : {valeur} {atout}")
    niveau = valeurs.index(valeur)
    return 3 + 6 * niveau + atout


def valeur_annonce(a: int) -> int:
    niveau = (a - 3) // 6
    return CAPOT if niveau == 9 else 80 + 10 * niveau


def atout_annonce(a: int) -> int:
    return (a - 3) % 6


def lire_annonce(texte: str) -> int:
    """'passe', 'coinche', 'surcoinche', '100C', '90TA', 'capotP'."""
    t = texte.strip().upper().replace(" ", "")
    fixes = {"PASSE": PASSE, "COINCHE": COINCHE, "SURCOINCHE": SURCOINCHE}
    if t in fixes:
        return fixes[t]
    for i in (4, 5, 0, 1, 2, 3):  # TA et SA avant T
        n = NOMS_ATOUT[i]
        if t.endswith(n):
            debut = t[: -len(n)]
            if debut == "CAPOT":
                return annonce("capot", i)
            if debut.isdigit():
                return annonce(int(debut), i)
    raise ValueError(f"annonce inconnue : {texte!r}")


def nom_annonce(a: int) -> str:
    if a < 3:
        return ("passe", "coinche", "surcoinche")[a]
    v, at = valeur_annonce(a), atout_annonce(a)
    s = SYMBOLES[at] if at < 4 else NOMS_ATOUT[at]
    return f"{'capot' if v == CAPOT else v} {s}"


@dataclass(frozen=True)
class Contrat:
    valeur: int
    atout: int
    preneur: int
    multiplicateur: int = 1

    def __str__(self):
        suffixe = {1: "", 2: " coinché", 4: " surcoinché"}[self.multiplicateur]
        return f"{nom_annonce(annonce(self.valeur, self.atout))} par {JOUEURS[self.preneur]}{suffixe}"


@dataclass(frozen=True)
class Observation:
    """Tout ce qu'un joueur a le droit de savoir, et rien d'autre.

    C'est le SEUL objet transmis à un agent. Les mains des autres n'y sont pas.
    """

    joueur: int
    main: int  # cartes encore en main (masque)
    main_initiale: int
    donneur: int
    phase: str
    annonces: tuple[tuple[int, int], ...]  # (joueur, annonce), dans l'ordre
    contrat: Contrat | None
    cartes_jouees: tuple[tuple[int, int], ...]  # (joueur, carte), dans l'ordre
    points: tuple[int, int]  # points de cartes ramassés par équipe
    plis: tuple[int, int]
    belotes: tuple[tuple[int, int], ...]  # (joueur, couleur) annoncées à voix haute
    exclues: tuple[int, ...]  # par joueur : cartes qu'il n'a certainement pas (déduction publique)
    actions: tuple[int, ...]  # actions légales, vide si ce n'est pas son tour
    scores_partie: tuple[int, int]


@dataclass(frozen=True)
class Resultat:
    contrat: Contrat | None  # None : tout le monde a passé
    reussi: bool | None
    points: tuple[int, int]  # points de cartes, dix de der ou prime de capot compris
    belotes: tuple[int, int]  # points de belote
    plis: tuple[int, int]
    marque: tuple[int, int]  # ce qui s'ajoute au score de la partie


class Donne:
    """L'état complet, cartes cachées comprises. Un agent n'y a jamais accès."""

    __slots__ = ("mains_initiales", "mains", "donneur", "tour", "phase",
                 "annonces", "contrat", "_passes", "sonde", "jouees", "entameur", "carte_maitre",
                 "joueur_maitre", "nb_pli", "points", "plis", "belotes", "exclues", "gagnants", "scores_partie")

    def __init__(self, mains, donneur: int, scores_partie=(0, 0)):
        mains = [m if isinstance(m, int) else masque(m) for m in mains]
        if len(mains) != 4 or any(m.bit_count() != 8 for m in mains) \
                or mains[0] | mains[1] | mains[2] | mains[3] != JEU_COMPLET:
            raise ValueError("il faut 4 mains de 8 cartes, sans doublon")
        if not 0 <= donneur <= 3:
            raise ValueError("donneur doit être entre 0 et 3")
        self.mains_initiales = tuple(mains)
        self.mains = mains
        self.donneur = donneur
        self.tour = (donneur + 1) % 4
        self.phase = ENCHERES
        self.annonces: list[tuple[int, int]] = []
        self.contrat: Contrat | None = None
        self._passes = 0
        self.sonde: int | None = None  # joueur à qui proposer une coinche à la volée
        self.jouees: list[tuple[int, int]] = []
        self.entameur = self.tour
        self.carte_maitre = -1
        self.joueur_maitre = -1
        self.nb_pli = 0  # cartes dans le pli en cours
        self.points = [0, 0]
        self.plis = [0, 0]
        self.belotes: list[tuple[int, int]] = []
        # Cartes que chacun n'a certainement plus, déduites du seul jeu visible.
        self.exclues = [0, 0, 0, 0]
        self.gagnants: list[int] = []  # gagnant de chaque pli
        self.scores_partie = tuple(scores_partie)

    def copier(self) -> "Donne":
        """Copie indépendante, pour la recherche."""
        d = object.__new__(Donne)
        for a in Donne.__slots__:
            v = getattr(self, a)
            setattr(d, a, v[:] if type(v) is list else v)
        return d

    # ---------------------------------------------------------------- actions
    def actions(self) -> list[int]:
        if self.phase == JEU:
            return liste(self.masque_legal())
        if self.phase == ENCHERES:
            return self._annonces_legales()
        return []

    def jouer(self, action: int) -> None:
        if self.phase == JEU:
            if not (0 <= action < 32 and self.masque_legal() >> action & 1):
                raise ValueError(f"carte illégale : {action}")
            self._jouer_carte(action)
        elif self.phase == ENCHERES:
            if action not in self._annonces_legales():
                raise ValueError(f"annonce illégale : {action}")
            self._annoncer(action)
        else:
            raise ValueError("la donne est finie")

    # --------------------------------------------------------------- enchères
    def _annonces_legales(self) -> list[int]:
        c = self.contrat
        if c is None:
            return [PASSE, *range(3, NB_ANNONCES)]
        if c.multiplicateur == 2:  # seule l'équipe du preneur parle encore
            return [PASSE, SURCOINCHE]
        r = [PASSE]
        if (self.tour - c.preneur) % 2:
            r.append(COINCHE)
        r.extend(range(3 + 6 * ((annonce(c.valeur, 0) - 3) // 6 + 1), NB_ANNONCES))
        return r

    def _annoncer(self, a: int) -> None:
        j, c = self.tour, self.contrat
        self.sonde = None
        if a == COINCHE or a == SURCOINCHE:
            return self._multiplier(j)
        self.annonces.append((j, a))
        self.tour = (j + 1) % 4
        if a == PASSE:
            self._passes += 1
            if c is None:
                if self._passes == 4:
                    self.phase = FINIE
            elif c.multiplicateur == 2:
                self.tour = (j + 2) % 4  # le partenaire du preneur, ou le preneur
                if self._passes == 2:
                    self._commencer_jeu()
            elif self._passes == 4:  # les quatre joueurs, preneur compris
                self._commencer_jeu()
            return
        self._passes = 0
        self.contrat = Contrat(valeur_annonce(a), atout_annonce(a), j)
        # Le joueur suivant peut coincher à son tour ; l'autre adversaire, à la volée.
        self.sonde = (j + 3) % 4

    def peut_coincher(self, joueur: int) -> bool:
        """Coinche ou surcoinche, à son tour ou à la volée."""
        c = self.contrat
        if self.phase != ENCHERES or c is None:
            return False
        adversaire = (joueur - c.preneur) % 2 == 1
        return adversaire if c.multiplicateur == 1 else not adversaire

    def coincher(self, joueur: int) -> None:
        """Coinche (défense) ou surcoinche (équipe du preneur), même hors de son tour."""
        if not self.peut_coincher(joueur):
            raise ValueError(f"{JOUEURS[joueur]} ne peut pas coincher")
        self._multiplier(joueur)

    def _multiplier(self, j: int) -> None:
        c = self.contrat
        self.sonde = None
        self._passes = 0
        self.annonces.append((j, COINCHE if c.multiplicateur == 1 else SURCOINCHE))
        self.contrat = Contrat(c.valeur, c.atout, c.preneur, c.multiplicateur * 2)
        self.tour = (j + 1) % 4
        if self.contrat.multiplicateur == 4:
            self._commencer_jeu()

    # ------------------------------------------- à qui de décider (pour les agents)
    def decideur(self) -> tuple[int, bool]:
        """(joueur, à la volée ?). Après une enchère, l'adversaire dont ce n'est pas le
        tour est d'abord consulté : il peut coincher à la volée."""
        return (self.tour, False) if self.sonde is None else (self.sonde, True)

    def repondre(self, action: int) -> None:
        """Applique la réponse du décideur courant."""
        if self.sonde is None:
            self.jouer(action)
        elif action == COINCHE:
            self.coincher(self.sonde)
        elif action == PASSE:  # il ne dit rien : personne n'en sait rien
            self.sonde = None
        else:
            raise ValueError("à la volée, on ne peut que coincher")

    def _commencer_jeu(self) -> None:
        self.phase = JEU
        self.tour = self.entameur = (self.donneur + 1) % 4

    # --------------------------------------------------------- jeu de la carte
    def masque_legal(self) -> int:
        """Cartes jouables par le joueur dont c'est le tour."""
        main = self.mains[self.tour]
        if self.nb_pli == 0:
            return main
        atout, maitre = self.contrat.atout, self.carte_maitre
        demandee = self.jouees[-self.nb_pli][1] >> 3
        fournir = main & MASQUE_COULEUR[demandee]
        if fournir:
            if atout == TA or atout == demandee:
                return fournir & SUPERIEURES[atout][maitre] or fournir
            return fournir
        if atout >= 4:  # pas de coupe à Tout Atout ni à Sans Atout
            return main
        atouts = main & MASQUE_COULEUR[atout]
        if not atouts or (self.joueur_maitre - self.tour) % 4 == 2:  # partenaire maître
            return main
        if maitre >> 3 == atout:  # un adversaire a coupé
            # Surcouper si possible ; sinon libre : sous-couper ou pisser.
            return atouts & SUPERIEURES[atout][maitre] or main
        return atouts

    def _jouer_carte(self, c: int) -> None:
        j, atout = self.tour, self.contrat.atout
        self.mains[j] ^= 1 << c
        self.jouees.append((j, c))
        rang, couleur = c & 7, c >> 3
        if self.nb_pli:
            self._deduire(j, couleur, c, atout)
        if (rang == RR or rang == RD) and couleur == atout:  # pas de belote à Tout Atout
            paire = (1 << (couleur * 8 + RR)) | (1 << (couleur * 8 + RD))
            # Annoncée à la première des deux cartes : tout le monde sait où est l'autre.
            if self.mains_initiales[j] & paire == paire and self.mains[j] & paire:
                self.belotes.append((j, couleur))
                for k in range(4):
                    if k != j:
                        self.exclues[k] |= paire
        if self.nb_pli == 0 or BATTENT[atout][self.carte_maitre] >> c & 1:
            self.carte_maitre, self.joueur_maitre = c, j
        self.nb_pli += 1
        if self.nb_pli < 4:
            self.tour = (j + 1) % 4
            return
        g = self.joueur_maitre
        p = POINTS[atout]
        self.points[g % 2] += sum(p[x] for _, x in self.jouees[-4:])
        self.plis[g % 2] += 1
        self.gagnants.append(g)
        self.tour = self.entameur = g
        self.nb_pli = 0
        self.carte_maitre = self.joueur_maitre = -1
        if len(self.gagnants) == 8:
            self.points[g % 2] += PRIME_CAPOT if self.plis[g % 2] == 8 else DIX_DE_DER
            self.phase = FINIE

    def _deduire(self, j: int, couleur: int, c: int, atout: int) -> None:
        """Ce que la carte `c` révèle, puisqu'elle était légale."""
        demandee, maitre = self.jouees[-self.nb_pli - 1][1] >> 3, self.carte_maitre
        plus_forts = SUPERIEURES[atout][maitre]
        if couleur == demandee:
            if (atout == TA or atout == demandee) and not plus_forts >> c & 1:
                self.exclues[j] |= plus_forts
            return
        self.exclues[j] |= MASQUE_COULEUR[demandee]
        if atout < 4 and (self.joueur_maitre - j) % 4 != 2:
            if maitre >> 3 == atout:
                if not plus_forts >> c & 1:
                    self.exclues[j] |= plus_forts
            elif couleur != atout:
                self.exclues[j] |= MASQUE_COULEUR[atout]

    # ------------------------------------------------------------------ marque
    def resultat(self) -> Resultat:
        if self.phase != FINIE:
            raise ValueError("la donne n'est pas finie")
        c = self.contrat
        if c is None:
            return Resultat(None, None, (0, 0), (0, 0), (0, 0), (0, 0))
        belotes = [0, 0]
        for j, _ in self.belotes:
            belotes[j % 2] += BELOTE
        att = c.preneur % 2
        dfs = 1 - att
        if c.valeur == CAPOT:
            reussi = self.plis[att] == 8
        else:
            seuil = SEUIL_80 if c.valeur == 80 else c.valeur
            reussi = self.points[att] + belotes[att] >= seuil
        mise = c.valeur * c.multiplicateur
        marque = [0, 0]
        if reussi:
            marque[att] = self.points[att] + mise
            marque[dfs] = self.points[dfs]
        else:
            marque[dfs] = (250 if c.valeur == CAPOT else 160) + mise
        return Resultat(c, reussi, tuple(self.points), tuple(belotes), tuple(self.plis),
                        (marque[0] + belotes[0], marque[1] + belotes[1]))

    # ------------------------------------------------------------- information
    def observation(self, joueur: int) -> Observation:
        if self.phase == ENCHERES and self.sonde == joueur:
            actions = (PASSE, COINCHE)
        else:
            actions = tuple(self.actions()) if joueur == self.tour else ()
        return Observation(
            joueur=joueur,
            main=self.mains[joueur],
            main_initiale=self.mains_initiales[joueur],
            donneur=self.donneur,
            phase=self.phase,
            annonces=tuple(self.annonces),
            contrat=self.contrat,
            cartes_jouees=tuple(self.jouees),
            points=tuple(self.points),
            plis=tuple(self.plis),
            belotes=tuple(self.belotes),
            exclues=tuple(self.exclues),
            actions=actions,
            scores_partie=self.scores_partie,
        )
