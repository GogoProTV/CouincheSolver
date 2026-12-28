"""Met un agent entraîné sur le PC dans le site.

À lancer avec le Python de l'application complète (dossier coinche, sous-dossier .venv) :
    python convertir_agent.py chemin/vers/agents/mon_agent.pt
Le fichier créé dans moteur/agents est ensuite à envoyer sur GitHub."""
import sys
from pathlib import Path

import numpy as np
import torch

for f in map(Path, sys.argv[1:]):
    d = torch.load(f, map_location="cpu", weights_only=True)
    if d.get("version") != 6:
        sys.exit(f"{f.name} vient d'une ancienne version : entraîne-le un peu avec la dernière, puis recommence.")
    sortie = Path(__file__).resolve().parent.parent / "moteur" / "agents" / f"{f.stem}.npz"
    sortie.parent.mkdir(exist_ok=True)
    np.savez_compressed(sortie, **{k: v.float().numpy() for k, v in d["modele"].items()})
    print("Prêt :", sortie)
