---
numero: A
titre: Guide d'installation et de mise à jour
sous: ISO, zip sur une Debian 13 existante, machine physique ou VMware, mise à jour depuis GitHub, retour arrière
image: 04-iso.svg
---
# Guide d'installation et de mise à jour

## 1. Ce qu'il faut

| | Minimum | Conseillé |
|---|---|---|
| Machine | PC, mini-PC, portable ou machine virtuelle x86-64 | 2 cœurs et plus |
| Mémoire | 2 Go | 4 Go ; **8 Go** avec les applications |
| Disque | 25 Go | 100 Go avec les applications et les sauvegardes |
| Réseau | une carte | deux cartes pour une passerelle (zones verte et rouge) |

## 2. Trois façons d'installer

| Méthode | Fichier | Section |
|---|---|---|
| A — ISO sur une machine physique ou virtuelle | `mcie-server-{{VERSION}}-debian-13-amd64-netinst.iso` (Releases) | 3 |
| B — zip sur une Debian 13 existante | `mcie-server-{{VERSION}}-debian13.zip` (`telechargements/`) | 4 |
| C — sans questions | `iso/reponses.cfg` | 5 |

## 3. Méthode A — ISO

1. Téléchargez l'ISO dans les **Releases** (https://github.com/mcie-project/mcie-server/releases), ou fabriquez-la : `sh telechargements/fabriquer-iso-mcie-server.sh debian-13.X.0-amd64-netinst.iso` (guide 9).
2. Vérifiez-la : `sha256sum -c mcie-server-{{VERSION}}-debian-13-amd64-netinst.iso.sha256`.
3. Copiez-la sur une clé USB (Rufus en mode **DD**, balenaEtcher, Ventoy) ou montez-la dans **VMware Workstation Pro** (Debian 12.x 64 bits ou plus récent, 4 Go, 40 Go, carte en *pont*, UEFI ou BIOS).
4. Menu MCIE : **serveur** (ligne de commande) ou **bureau graphique Xfce**.
5. Questions MCIE : profil, applications et serveurs à installer, domaine, nom complet, e-mail Let's Encrypt.
6. Premier démarrage : tout s'installe seul (`sudo tail -f /var/log/mcie-installation.log`), puis portail `https://IP:10990`, compte `admin` / `admin`, nouveau mot de passe exigé.

## 4. Méthode B — zip sur une Debian 13 existante

```
sudo apt-get install -y unzip
unzip mcie-server-{{VERSION}}-debian13.zip && cd mcie-server-{{VERSION}}
sudo sh install.sh --profil fichiers                       # ou passerelle, ad, web, webcomplet, complet, mcie, applis ; --minimal
sudo sh install.sh --applis mcie_itsm,mcie_visio,nginx      # applications et serveurs à la carte
```

## 5. Méthode C — sans questions

Copiez `iso/reponses.cfg.exemple` en `iso/reponses.cfg` (type, domaine, nom, profil, applications, mot de passe), puis construisez l'ISO. **Le fichier est copié en clair sur l'ISO** : ne diffusez pas une ISO construite avec lui.

## 6. Après l'installation

- Portail : `https://IP:10990` (adresse affichée à l'écran de connexion, ou `mcie-portail`).
- **Assistant de démarrage** : nom, zones du réseau, certificat, double authentification (guide 2).
- Vérifier : portail › *Diagnostic*, ou `sudo mcie-server --diagnostic`.

## 7. Mettre à jour

| Situation | Commande |
|---|---|
| depuis GitHub (Release la plus récente) | portail › *Aide › Mise à jour (GitHub)*, ou `sudo mcie-mise-a-jour` |
| voir seulement les versions | `sudo mcie-mise-a-jour --verifier` |
| sans Internet, avec le zip | `sudo mcie-mise-a-jour --depuis /chemin/du/dossier` (dossier contenant `mcie-server-*-debian13.zip` et `SHA256SUMS`) |
| à la main | `unzip mcie-server-X.Y.Z-debian13.zip && cd mcie-server-X.Y.Z && sudo sh install.sh` |

La mise à jour vérifie l'empreinte SHA-256, garde la configuration (`/etc/mcie-server`) et réapplique les réglages. Les **applications MCIE** déjà installées sont mises à jour avec la version fournie (journal : `/var/log/mcie-server-maj-APPLI.log`).

## 8. Revenir en arrière

- **Réseau et pare-feu** : sans confirmation sous 3 minutes, l'ancienne configuration revient seule.
- **Un fichier refusé** par l'outil de vérification du service n'est jamais utilisé : l'ancien est remis.
- **Version précédente** : `sudo mcie-mise-a-jour --depuis DOSSIER` avec le zip de la version voulue.
- **Données** : restauration depuis la sauvegarde restic (guide 8).
