# MCIE Server 1.0.0 — application

Portail d'administration web d'un serveur d'infrastructure **Debian 13** (successeur libre de NethServer 7).

```bash
sudo sh install.sh                     # installe ou met à jour (portail + socle)
sudo sh install.sh --profil fichiers   # + profil : fichiers, passerelle, ad, web, complet, applis
sudo sh install.sh --applis glpi,ocs,zabbix,kanboard,nextcloud   # applications, dernières versions
sudo sh install.sh --minimal           # portail seul
```

Portail : `https://IP-DU-SERVEUR:10990` — identifiant `admin`, mot de passe initial `admin` (à changer à la première connexion).

| Élément | Emplacement |
|---|---|
| Code | `/opt/mcie-server/mcserver` |
| Configuration | `/etc/mcie-server/config.json` |
| Données | `/var/lib/mcie-server` |
| Service | `mcie-server-admin` |
| Commandes | `mcie-server`, `mcie-config`, `mcie-portail`, `mcie-reparer`, `mcie-rapport`, `mcie-mise-a-jour`, `mcie-energie`, `mcie-ssh`, `mcie-langue`, `mcie-stockage`, `mcie-bureau` |

Licence : GNU GPL version 3 ou ultérieure (fichier `LICENSE`).

Guides : dossier `guides/` (PDF), aussi dans le portail (Aide › Documentation) et sur https://github.com/mcie-project/mcie-server.
