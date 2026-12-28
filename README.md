# Coinche en ligne

Le site pour jouer à la coinche avec un ami, chacun sur son appareil. Il tourne sur Vercel.
L'entraînement des agents reste dans l'application du PC.

## Mettre en ligne

1. **GitHub** : crée un dépôt privé, puis « uploading an existing file ». Fais glisser **le contenu** de ce dossier
   (`api`, `moteur`, `public`, `vercel.json`, `requirements.txt`...), pas le dossier lui-même. Clique sur « Commit changes ».
2. **Vercel** : « Add New », « Project », choisis le dépôt, puis « Deploy ». Ne change aucun réglage.
3. **Base de données** : dans le projet Vercel, onglet « Storage », crée une base **Upstash for Redis**, offre gratuite,
   région en Europe (Paris ou Francfort si possible), et relie-la au projet.
4. **Redéployer** : onglet « Deployments », menu « ... » du dernier déploiement, « Redeploy ».

Ouvre ensuite l'adresse en `.vercel.app`, crée une partie et envoie le lien à ton ami.
Si un ami tombe sur une page de connexion Vercel, donne-lui l'adresse principale du projet (bouton « Visit »), pas celle
d'un déploiement précis. Au besoin : Settings, « Deployment Protection ».

## À savoir

- Le premier coup après une pause peut être un peu plus lent : le serveur se réveille.
- La partie avance quand au moins un joueur a la page ouverte. Sinon elle attend, et s'efface après 14 jours sans jeu.
- Chaque lien contient une clé. Celui qui l'a joue à cette place.

## Mettre un autre agent

Avec le Python de l'application du PC (`.venv` du dossier `coinche`) :

    python outils/convertir_agent.py chemin/vers/coinche/agents/mon_agent.pt

Envoie sur GitHub le fichier créé dans `moteur/agents`. Le site se met à jour seul, et l'agent apparaît dans la liste.

## Essayer sur un ordinateur Linux

    pip install -r requirements.txt
    python essayer.py

Les calculs lourds sont en C, compilés pour Linux (`moteur/natif`), comme sur Vercel.
