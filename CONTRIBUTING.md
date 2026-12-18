# Contribuer à MCIE Server

Merci de votre intérêt ! MCIE Server est un projet pour la communauté des administrateurs systèmes et réseaux.

Dépôt : https://github.com/mcie-project/mcie-server · Issues : https://github.com/mcie-project/mcie-server/issues

## Licence

MCIE Server est sous **GNU GPL version 3 ou ultérieure** (fichier `LICENSE`). En proposant une contribution, vous acceptez qu'elle soit diffusée sous cette même licence.

## Signaler un problème

1. Sur la machine concernée : `sudo mcie-reparer`, puis `sudo mcie-rapport`.
2. Ouvrez une *issue* en joignant `mcie-rapport-NOM-DATE.txt` (il ne contient **aucun mot de passe**, clé ni jeton) et décrivez : installation (ISO serveur / bureau, install.sh), machine, modules actifs, ce que vous attendiez, ce qui s'est passé.

## Proposer une modification

- Une branche par sujet, des commits courts, en français.
- **Python 3 sans dépendance externe** pour `mcie-server/mcserver`.
- Un nouveau module = une entrée dans `modules.py` (catalogue) + un générateur dans `gen.py` (+ sa vérification de syntaxe) + son ordre dans `gen.ORDRE`.
- Scripts **sh POSIX** (`sh -n` et `shellcheck` doivent passer).
- Vérifications avant une demande de fusion :

```bash
python3 -m py_compile mcie-server/mcserver/*.py
for f in mcie-server/install.sh mcie-server/systeme/*.sh mcie-server/bureau/*.sh iso/*.sh iso/mcie/*.sh; do sh -n "$f"; done
# essai complet sans toucher au système :
cd mcie-server && MCIESERVER_ROOT=/tmp/racine MCIESERVER_DRY=1 python3 -m mcserver --mot-de-passe-defaut
MCIESERVER_ROOT=/tmp/racine MCIESERVER_DRY=1 python3 -m mcserver --no-tls --port 18990    # puis http://127.0.0.1:18990
```

- Documentation : modifiez `docs/outils/sources/*.md` ou `PROJET.md`, puis `python3 docs/outils/construire.py`.
