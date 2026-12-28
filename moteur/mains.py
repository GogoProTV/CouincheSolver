"""Reconstruire des mains entières, comme une range au poker, et s'en servir pour parler à son partenaire.

MAINS. Le devin ne juge pas chaque carte toute seule. On place quelques cartes, on lui remontre la situation
avec ces cartes placées, il révise le reste, et ainsi de suite jusqu'à ce que chacun ait toute sa main. Si le
valet d'atout est placé chez le partenaire, le 9 devient plus ou moins probable chez lui ; si quelqu'un a déjà
trois piques, la quatrième compte autrement. Chaque main imaginée raconte donc une histoire qui se tient.

MESSAGES. Quand plusieurs cartes rapportent autant, l'agent se met à la place de son partenaire : « s'il me voit
jouer ça, que devinera-t-il de ma main ? » Il joue celle qui le renseigne le mieux, en évitant de trop renseigner
l'adversaire. Aucune convention n'est écrite : elles naissent parce que le devin apprend à lire ces cartes.
"""
from __future__ import annotations

import numpy as np

from .calcul import placer
from .canon import coder
from .reseau import douce, entrees
from .cartes import BATTENT, liste
from .donne import FINIE, JEU, Donne

TOURS = 5  # nombre de fois où le devin révise pendant qu'on place les cartes
PLANCHER = 0.002  # le devin peut se tromper : rien de possible n'est jamais tout à fait écarté
ADVERSAIRES = 0.5  # ce que coûte de renseigner un adversaire, comparé à renseigner son partenaire


def imaginer(modele, obs, perms, x, nombres, hasard, croy=None, tours=TOURS) -> list[np.ndarray]:
    """Pour chaque décision, des répartitions complètes des cartes cachées. x : ses entrées ; nombres : combien
    en imaginer. -> [(nombre, 4) cartes restantes de chacun, en vraies couleurs]."""
    ligne = np.repeat(np.arange(len(obs)), nombres)
    X = x[ligne]
    possible = X[:, 288:384].reshape(-1, 3, 32) > 0
    reste = possible.any(1)
    joues = np.zeros((len(obs), 4), np.int64)
    for i, o in enumerate(obs):
        for j, _ in o.cartes_jouees:
            joues[i, (j - o.joueur) % 4] += 1
    places = (8 - joues[:, 1:])[ligne]
    qui = np.full(reste.shape, -1, np.int64)
    for tour in range(tours, 0, -1):
        if not reste.any():
            break
        if tour == tours and croy is not None:
            q = croy[ligne]
        else:
            Y = X.copy()
            Y[:, 288:384] = possible.reshape(-1, 96).astype(np.float32)
            q = modele.deviner(Y)
        P = np.maximum(douce(q).astype(np.float64), PLANCHER) * possible
        tire, ok = placer(P, reste, places, hasard.random(reste.shape))
        if not ok:
            raise ValueError("Aucune répartition ne va avec ce qui a été joué.")
        # On ne garde que quelques cartes, au hasard ; le devin reverra les autres.
        garder = -(-reste.sum(1) // tour)
        rang = np.argsort(np.argsort(hasard.random(reste.shape) + ~reste * 9.0, 1), 1)
        pris = reste & (rang < garder[:, None])
        qui[pris] = tire[pris]
        reste &= ~pris
        for r in range(3):
            ici = pris & (tire == r)
            places[:, r] -= ici.sum(1)
            possible[:, r] = np.where(pris, ici, possible[:, r])
        possible &= ~((places == 0)[:, :, None] & reste[:, None])
    sortie, debut = [], 0
    for o, p, n in zip(obs, perms, nombres):
        v = qui[debut : debut + n]
        debut += n
        H = np.zeros((n, 4), np.int64)
        H[:, o.joueur] = o.main
        for s in range(4):  # couleur du réseau -> vraie couleur
            b = v[:, 8 * p[s] : 8 * p[s] + 8]
            for r in range(3):
                H[:, (o.joueur + 1 + r) % 4] |= ((b == r) << np.arange(8 * s, 8 * s + 8)).sum(1)
        sortie.append(H)
    return sortie


def continuer(o, mains) -> Donne:
    """La donne telle que la voit `o`, si les cartes étaient réparties comme `mains`."""
    d = object.__new__(Donne)
    jouees = [0] * 4
    for j, c in o.cartes_jouees:
        jouees[j] |= 1 << c
    d.mains, d.mains_initiales = [int(m) for m in mains], tuple(int(m) | v for m, v in zip(mains, jouees))
    d.donneur, d.tour, d.phase = o.donneur, o.joueur, JEU
    d.annonces, d.contrat, d._passes, d.sonde = list(o.annonces), o.contrat, 4, None
    d.jouees, d.nb_pli = list(o.cartes_jouees), len(o.cartes_jouees) % 4
    d.carte_maitre = d.joueur_maitre = -1
    for j, c in d.jouees[len(d.jouees) - d.nb_pli :]:
        if d.carte_maitre < 0 or BATTENT[o.contrat.atout][d.carte_maitre] >> c & 1:
            d.carte_maitre, d.joueur_maitre = c, j
    d.entameur = d.jouees[-d.nb_pli][0] if d.nb_pli else o.joueur
    d.points, d.plis, d.belotes, d.exclues = list(o.points), list(o.plis), list(o.belotes), list(o.exclues)
    d.gagnants, d.scores_partie = [0] * (len(d.jouees) // 4), o.scores_partie
    return d


def renseigner(modele, demandes) -> list[dict[int, float]]:
    """demandes : [(observation, cartes qui se valent, répartitions imaginées)].
    -> pour chacune, {carte: ce qu'elle apprend de ma main à mon partenaire}, plus grand = mieux."""
    mots, pts, ou = [], [], []
    for n, (o, cartes, H) in enumerate(demandes):
        for c in cartes:
            for h in H:
                d = continuer(o, h)
                d._jouer_carte(c)
                if d.phase == FINIE:
                    continue
                for r in (1, 2, 3):
                    v = d.observation((o.joueur + r) % 4)
                    m, p, _, perm = coder(v)
                    cache = [perm[k >> 3] * 8 + (k & 7) for k in liste(d.mains[o.joueur])]
                    mots.append(m)
                    pts.append(p)
                    # vu de lui, je suis à la place 4 - r ; mon partenaire compte plein, l'adversaire en moins
                    ou.append((n, c, 3 - r, cache, 1.0 if r == 2 else -ADVERSAIRES / 2))
    r = [{c: 0.0 for c in cartes} for _, cartes, _ in demandes]
    if not mots:
        return r
    l = np.log(np.maximum(douce(modele.deviner(entrees(np.array(mots, np.uint32), np.array(pts, np.float32)))), 1e-30))
    for v, (n, c, place, cache, poids) in zip(l, ou):
        r[n][c] += poids * float(v[place, cache].sum()) / len(demandes[n][2])
    return r
