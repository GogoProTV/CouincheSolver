"""La règle la plus importante : personne ne reçoit ce qu'il ne doit pas voir. Lancer : python -m pytest"""
import json
import random
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from moteur import site as S  # noqa: E402
from moteur.donne import annonce  # noqa: E402
from moteur.memoire import Locale  # noqa: E402
from moteur.salle import MODES, Refus, Salle  # noqa: E402


class Faux:
    def noms(self):
        return ["agent"]

    def decider(self, o, nom=""):
        return {"phase": o.phase, "action": o.actions[0], "choix": [{"a": a} for a in o.actions], "ms": 0}

    def ranges(self, o, nom=""):
        vues = o.main_initiale
        for _, c in o.cartes_jouees:
            vues |= 1 << c
        return {s: {"cartes": {c: 0.33 for c in range(32) if not vues >> c & 1}, "mains": [[0]]} for s in range(4) if s != o.joueur}


@pytest.fixture(autouse=True)
def vite(monkeypatch):
    monkeypatch.setattr(S, "AGENTS", Faux())
    monkeypatch.setattr(Salle, "_delai", lambda self, x: 0.0)
    S._lues.clear()
    S._vus.clear()


def ouvrir(mode="ensemble"):
    t = S.Site(Locale())
    h = t.demande("POST", "creer", {}, {"mode": mode, "noms": {"hote": "A", "invite": "B"}}, "")["cle"]
    return t, h, t.demande("GET", "etat", {}, {}, h)["cle_invite"]


def voir(t, cle, vu={}):
    """Comme la page : on redemande des nouvelles en disant ce qu'on a déjà vu."""
    x = t.demande("GET", "etat", {"v": vu.get(cle, ("",))[0]}, {}, cle)
    if not x.get("pareil"):
        vu[cle] = x["marque"], x
    return vu[cle][1]


def visibles(x):
    r = {c for m in x["mains"].values() for c in m} | {c for _, c in x["table"] + x["dernier"]}
    for a in x["ranges"].values():
        for s in a.values():
            r |= {int(c) for c in s["cartes"]} | {c for m in s.get("mains", []) for c in m}
    return r


def jouer_donne(t, h, i, controle=lambda q, x: None):
    r = random.Random(4)
    for _ in range(400):
        for q in (h, i):
            S._lues.clear() if r.random() < .5 else None  # comme si une autre machine répondait
            x = json.loads(json.dumps(voir(t, q)))
            controle(q, x)
            if x["phase"] == "finie":
                return x
            for s, a in x["actions"].items():
                c = annonce(80, 1) if annonce(80, 1) in a and x["contrat"] is None and x["phase"] == "encheres" else r.choice(a) if x["phase"] == "jeu" else 0
                t.demande("POST", "jouer", {}, {"place": int(s), "action": c, "coup": x["coup"]}, q)
                break
    raise AssertionError("la donne ne finit pas")


@pytest.mark.parametrize("mode", MODES)
def test_cartes_secretes_et_donne_complete(mode):
    t, h, i = ouvrir(mode)

    def controle(q, x):
        if x["phase"] == "finie":
            return
        p = S._deplier(t.base()("GET", f"coinche:{h.split('.')[0]}:e"))["partie"]["donne"]
        jouees = {a for _, a, _ in p["actes"][len(x["annonces"]):]}
        miennes = {c for s in x["places"] for c in p["mains"][s]}
        assert visibles(x) <= miennes | jouees
        assert "mains_completes" not in x and x["pense"] is None and h.split(".")[1] not in json.dumps(x)
        assert ("cle_invite" in x) == (q == h)
        with pytest.raises(Refus):
            t.demande("GET", "revoir", {"donne": "0"}, {}, q)
    x = jouer_donne(t, h, i, controle)
    assert x["resultat"] and len(x["mains_completes"]) == 4
    revue = t.demande("GET", "revoir", {"donne": "0"}, {}, i)
    assert revue["etapes"][-1]["phase"] == "finie"
    t.demande("POST", "suivante", {}, {}, h)
    assert t.demande("GET", "etat", {}, {}, h)["numero"] == 2


def test_liens_et_droits():
    t, h, i = ouvrir()
    nom = h.split(".")[0]
    for faux in ("", nom, nom + ".x", "autresalle." + h.split(".")[1], h[:-1], "../../x.y"):
        with pytest.raises(S.Erreur) as e:
            t.demande("GET", "etat", {}, {}, faux)
        assert e.value.code == 403
    for r in ("nouvelle", "regler", "lien"):
        with pytest.raises(S.Erreur):
            t.demande("POST", r, {}, {}, i)
    x = t.demande("GET", "etat", {}, {}, h)
    with pytest.raises(Refus):  # la place de l'autre
        t.demande("POST", "jouer", {}, {"place": 2, "action": 0, "coup": x["coup"]}, h)
    t.demande("POST", "lien", {}, {}, h)
    with pytest.raises(S.Erreur):
        t.demande("GET", "etat", {}, {}, i)


def test_deux_coups_en_meme_temps():
    t, h, i = ouvrir("seul")
    for _ in range(50):
        x = voir(t, h)
        if x["actions"]:
            break
    r = []

    def coup():
        try:
            r.append(t.demande("POST", "jouer", {}, {"place": 0, "action": 0, "coup": x["coup"]}, h))
        except Refus:
            pass
    f = [threading.Thread(target=coup) for _ in range(8)]
    [a.start() for a in f], [a.join() for a in f]
    assert len(r) == 1


def test_sa_carte_revient_tout_de_suite():
    """Jouer rend la table avec le coup, sans faire attendre l'agent suivant ; et une machine en retard s'en sort."""
    t, h, i = ouvrir("seul")
    for _ in range(50):
        x = voir(t, h)
        if x["actions"]:
            break
    vieux = dict(S._lues)
    y = t.demande("POST", "jouer", {}, {"place": 0, "action": 0, "coup": x["coup"]}, h)
    assert y["coup"] == x["coup"] + 1 and y["annonces"][-1][:2] == [0, 0] and y["agent_reflechit"]
    S._lues.update(vieux)  # une autre machine, qui n'a pas vu ce coup
    with pytest.raises(Refus):
        t.demande("POST", "jouer", {}, {"place": 0, "action": 0, "coup": x["coup"]}, h)
    S._lues.update(vieux)
    assert t.demande("POST", "regler", {}, {"vitesse": "rapide"}, h)["coup"] == y["coup"]
