# MCIE Server 2.0.0 pour Debian 13

**Serveur d'infrastructure complet pour Debian 13 « trixie » — le successeur libre de NethServer 7 : fichiers, annuaire (jusqu'à Active Directory), pare-feu et passerelle, DNS / DHCP, VPN, web (Apache, Nginx, Tomcat, PHP 7.4 à 8.5), bases de données (MariaDB 11.8 et 10.11, PostgreSQL, phpMyAdmin), sauvegardes, **les applications MCIE (ITSM, Supervision, Kanban, Visio, Cloud)** et, au choix, GLPI, OCS Inventory, Zabbix, Kanboard et Nextcloud Hub en dernière version, piloté depuis un portail web en français, avec une ISO d'installation prête à l'emploi.**
Projet communautaire pour les administrateurs systèmes et réseaux, sous licence GPL-3.0 — Serge Martins · Martins & Cie · [inframcie.fr](https://inframcie.fr) · projet frère de [MCIE Mail](https://github.com/mcie-project/mcie-mail)

**Dépôt** : [github.com/mcie-project/mcie-server](https://github.com/mcie-project/mcie-server) · **ISO** : [Releases](https://github.com/mcie-project/mcie-server/releases) · **Problèmes** : [Issues](https://github.com/mcie-project/mcie-server/issues) · compte GitHub [mcie-project](https://github.com/mcie-project)

![Menu de démarrage de l'ISO MCIE Server (UEFI)](docs/images/demarrage/menu-uefi.png)

## Sommaire

1. [Fonctions](#1-fonctions)
2. [Démarrage rapide](#2-démarrage-rapide)
3. [Créer l'ISO](#3-créer-liso)
4. [Le portail](#4-le-portail)
5. [Documentation](#5-documentation)
6. [Arborescence du dépôt](#6-arborescence-du-dépôt)
7. [Ports](#7-ports)
8. [Commandes](#8-commandes)
9. [Contribuer, licence, publier](#9-contribuer-licence-publier)

> Toutes les fonctions de NethServer 7 et leur équivalent MCIE Server : [guide 10](docs/mcie-server-10-nethserver7.md) · explication complète du projet : [PROJET.md](PROJET.md) · problèmes rencontrés et correctifs : [CORRECTIFS.md](CORRECTIFS.md).

> **Nouveau en 2.0.0** : applications MCIE (ITSM, Supervision, Kanban, Visio, Cloud) fournies avec MCIE Server ; Apache, Nginx, Tomcat, PHP 7.4 à 8.5, MariaDB 10.11 et phpMyAdmin ; [guide d'installation et de mise à jour](docs/pdf/mcie-server-annexe-installation-mise-a-jour.pdf).

## 1. Fonctions

| Domaine | MCIE Server 2.0 | Équivalent NethServer 7 |
|---|---|---|
| Système | tableau de bord, réglages, réseau (zones vert / rouge / bleu / orange, VLAN, pont, agrégat, alias, PPPoE, routes), certificats (Let's Encrypt, import), services, stockage (RAID, SMART, analyseur), SSH, journaux | System, Network, Services, Certificates, Storage, SSH, Disk analyzer, Logs |
| Annuaire | comptes locaux (Linux + Samba), **contrôleur de domaine Samba AD**, annuaire distant (LDAP Synology, AD) | Users and groups |
| Fichiers | partages Samba : droits par groupe, corbeille, invité, macOS, versions précédentes, dossiers personnels | Shared folders |
| Pare-feu | **nftables** par zones, NAT, redirections, règles, limitation de débit, anti force brute SSH | Firewall (Shorewall) |
| DNS / DHCP | dnsmasq : DNS local, transferts conditionnels, DHCP, réservations, PXE, blocage pub | DNS, DHCP and PXE |
| VPN | **WireGuard** (QR code) + OpenVPN (.ovpn tout-en-un) | VPN (OpenVPN, IPsec) |
| Proxy | Squid : transparent, listes, horaires, recherche sécurisée | Web proxy, Web filter |
| Sécurité | Suricata (IDS/IPS), bouclier anti-menaces (FireHOL, Spamhaus), fail2ban, ClamAV | IPS, Threat shield, Fail2ban, Antivirus |
| Serveurs web | **Apache** (sites, proxy inverse), **Nginx**, **Tomcat 10.1 / 11**, **PHP 7.4 à 8.5** côte à côte (version choisie par site), **phpMyAdmin** | Web server, PHP SCL, phpMyAdmin |
| Bases de données | **MariaDB 11.8** et PostgreSQL 17 (Debian), **MariaDB 10.11 LTS** (conteneur officiel, port 3307) | MySQL / MariaDB (SCL) |
| Services | FTP (vsftpd), NTP (chrony), CUPS, XMPP (Prosody), conteneurs (Podman), lien MCIE Mail | Web server, Reverse proxy, Databases, FTP, Chat, Docker, Email |
| Applications MCIE | **MCIE ITSM** (10980), **MCIE Supervision** (10970), **MCIE Kanban** (10960), **MCIE Visio** (10950), **MCIE Cloud** (10940) : fournies avec MCIE Server, installées sans GitHub, sauvegardées avec le serveur | — |
| Autres applications | **GLPI**, **OCS Inventory**, **Zabbix 8.0 LTS**, **Kanboard**, **Nextcloud Hub renforcé** (Redis, cron, Office en ligne) : dernières versions officielles, choisies dès l'ISO, publiées en HTTPS, mises à jour chaque nuit | Nextcloud, Collabora (les autres n'existaient pas) |
| Exploitation | sauvegarde **restic chiffrée**, onduleur (NUT), SNMP, statistiques (vnStat, SMART), mises à jour automatiques, diagnostic, réparation, rapport, mise à jour depuis GitHub | Backup, UPS, SNMP, Statistics, Software center |

**Ce qui est mieux que NethServer 7** : Debian 13 maintenu, chaque fichier vérifié avant usage et remis en cas d'erreur, **retour arrière automatique** du réseau et du pare-feu, double authentification, journal d'audit, profils prêts à l'emploi, **applications de gestion en dernière version choisies pendant l'installation**, WireGuard, nftables, menu de démarrage MCIE avec choix serveur / bureau.

**Matériel** : PC, mini-PC, portable ou machine virtuelle x86-64 ; 2 cœurs, 2 Go de RAM (4 Go conseillés ; **8 Go** avec toutes les applications), 25 Go de disque (100 Go avec les applications) ; 2 cartes réseau pour une passerelle.

## 2. Démarrage rapide

**Avec l'ISO** (conseillé) :

1. Démarrez sur l'ISO : **MCIE Server - serveur** ou **MCIE Server - bureau graphique Xfce**.
2. Questions MCIE : profil (fichiers, passerelle, contrôleur de domaine, web, serveurs web complets, tout-en-un, applications MCIE, autres applications), **applications et serveurs à installer** (cases à cocher : applications MCIE, Nginx, Tomcat, MariaDB 10.11, phpMyAdmin, GLPI, OCS Inventory, Zabbix, Kanboard, Nextcloud), domaine `inframcie.fr`, nom `serveur.inframcie.fr`.
3. Premier démarrage : tout s'installe seul (`sudo tail -f /var/log/mcie-installation.log`).
4. Portail : `https://IP:10990`, compte **`admin` / `admin`**, nouveau mot de passe exigé ; puis l'**assistant de démarrage**.

**Sur un Debian 13 existant** :

```bash
unzip mcie-server-2.0.0-debian13.zip && cd mcie-server-2.0.0
sudo sh install.sh --profil fichiers          # ou passerelle, ad, web, webcomplet, complet, mcie, applis ; --minimal pour le portail seul
sudo sh install.sh --applis mcie_itsm,mcie_visio,nginx,tomcat   # applications MCIE, serveurs, ou glpi, ocs, zabbix, kanboard, nextcloud
```

## 3. Créer l'ISO

```bash
sudo apt-get install xorriso cpio gzip
wget https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/debian-13.X.0-amd64-netinst.iso
sh iso/construire-iso.sh debian-13.X.0-amd64-netinst.iso
# → mcie-server-2.0.0-debian-13-amd64-netinst.iso + .sha256 (démarrage BIOS et UEFI, menu MCIE)
```

- **Sans cloner** : `sh telechargements/fabriquer-iso-mcie-server.sh debian-13.X.0-amd64-netinst.iso` (le kit est inclus dans le script).
- **GitHub Actions** : *Actions › ISO › Run workflow*, ou une étiquette `v*` : ISO, zip et `SHA256SUMS` joints à la **Release**.
- Installation sans questions : `iso/reponses.cfg.exemple` → `iso/reponses.cfg`.

| Menu BIOS (isolinux) | Menu UEFI (GRUB, thème MCIE) |
|---|---|
| ![BIOS](docs/images/demarrage/menu-bios.png) | ![UEFI](docs/images/demarrage/menu-uefi.png) |

## 4. Le portail

![Tableau de bord](docs/images/captures/tableau-de-bord.png)

| | |
|---|---|
| ![Centre logiciel](docs/images/captures/centre.png) | ![Pare-feu](docs/images/captures/parefeu.png) |
| ![VPN WireGuard](docs/images/captures/vpn.png) | ![Utilisateurs](docs/images/captures/utilisateurs.png) |

Bureau graphique : menu **Applications › MCIE Server** (Administration, Utilisateurs, Dossiers partagés, Diagnostic, Réparer, Rapport, Mise à jour, Guides) et fond d'écran MCIE Server.

![Fond d'écran](mcie-server/bureau/mcie-server-fond-1920x1080.png)

## 5. Documentation

| Manuel | Pour | PDF | HTML |
|---|---|---|---|
| **Manuel 1 — Installer et configurer l'ISO** | tous | [PDF](docs/pdf/mcie-server-manuel-1-installation-iso.pdf) | [HTML](docs/html/mcie-server-manuel-1-installation-iso.html) |
| **Manuel 2 — MCIE Server** | administrateur | [PDF](docs/pdf/mcie-server-manuel-2-mcie-server.pdf) | [HTML](docs/html/mcie-server-manuel-2-mcie-server.html) |
| **Manuel 3 — Les applications** | administrateur | [PDF](docs/pdf/mcie-server-manuel-3-applications.pdf) | [HTML](docs/html/mcie-server-manuel-3-applications.html) |
| **Manuel 4 — Créer l'ISO** | mainteneur | [PDF](docs/pdf/mcie-server-manuel-4-creation-iso.pdf) | [HTML](docs/html/mcie-server-manuel-4-creation-iso.html) |
| **Annexe — Guide d'installation et de mise à jour** | tous | [PDF](docs/pdf/mcie-server-annexe-installation-mise-a-jour.pdf) | [HTML](docs/html/mcie-server-annexe-installation-mise-a-jour.html) |

| Guide | PDF | HTML | Markdown |
|---|---|---|---|
| 0. MCIE Server de A à Z | [PDF](docs/pdf/mcie-server-00-de-a-a-z.pdf) | [HTML](docs/html/mcie-server-00-de-a-a-z.html) | [MD](docs/mcie-server-00-de-a-a-z.md) |
| 1. Installation | [PDF](docs/pdf/mcie-server-01-installation.pdf) | [HTML](docs/html/mcie-server-01-installation.html) | [MD](docs/mcie-server-01-installation.md) |
| 2. Premiers pas dans le portail | [PDF](docs/pdf/mcie-server-02-premiers-pas.pdf) | [HTML](docs/html/mcie-server-02-premiers-pas.html) | [MD](docs/mcie-server-02-premiers-pas.md) |
| 3. Réseau, pare-feu et passerelle | [PDF](docs/pdf/mcie-server-03-reseau-parefeu.pdf) | [HTML](docs/html/mcie-server-03-reseau-parefeu.html) | [MD](docs/mcie-server-03-reseau-parefeu.md) |
| 4. Annuaire et dossiers partagés | [PDF](docs/pdf/mcie-server-04-annuaire-partages.pdf) | [HTML](docs/html/mcie-server-04-annuaire-partages.html) | [MD](docs/mcie-server-04-annuaire-partages.md) |
| 5. DNS, DHCP, heure, VPN et proxy | [PDF](docs/pdf/mcie-server-05-services-reseau.pdf) | [HTML](docs/html/mcie-server-05-services-reseau.html) | [MD](docs/mcie-server-05-services-reseau.md) |
| 6. Web, bases de données et services | [PDF](docs/pdf/mcie-server-06-web-bdd-services.pdf) | [HTML](docs/html/mcie-server-06-web-bdd-services.html) | [MD](docs/mcie-server-06-web-bdd-services.md) |
| 7. Sécurité | [PDF](docs/pdf/mcie-server-07-securite.pdf) | [HTML](docs/html/mcie-server-07-securite.html) | [MD](docs/mcie-server-07-securite.md) |
| 8. Exploitation au quotidien | [PDF](docs/pdf/mcie-server-08-exploitation.pdf) | [HTML](docs/html/mcie-server-08-exploitation.html) | [MD](docs/mcie-server-08-exploitation.md) |
| 9. Construction de l'ISO | [PDF](docs/pdf/mcie-server-09-construction-iso.pdf) | [HTML](docs/html/mcie-server-09-construction-iso.html) | [MD](docs/mcie-server-09-construction-iso.md) |
| 10. NethServer 7 → MCIE Server | [PDF](docs/pdf/mcie-server-10-nethserver7.pdf) | [HTML](docs/html/mcie-server-10-nethserver7.html) | [MD](docs/mcie-server-10-nethserver7.md) |
| 11. Applications d'autres éditeurs | [PDF](docs/pdf/mcie-server-11-applications.pdf) | [HTML](docs/html/mcie-server-11-applications.html) | [MD](docs/mcie-server-11-applications.md) |
| 12. Serveurs web, PHP et bases de données | [PDF](docs/pdf/mcie-server-12-serveurs-web-php-bdd.pdf) | [HTML](docs/html/mcie-server-12-serveurs-web-php-bdd.html) | [MD](docs/mcie-server-12-serveurs-web-php-bdd.md) |
| 13. Applications MCIE | [PDF](docs/pdf/mcie-server-13-applications-mcie.pdf) | [HTML](docs/html/mcie-server-13-applications-mcie.html) | [MD](docs/mcie-server-13-applications-mcie.md) |
| **Guide complet** | [PDF](docs/pdf/mcie-server-guide-complet.pdf) | [HTML](docs/html/mcie-server-guide-complet.html) | — |
| **Rapport de projet** | [PDF](docs/pdf/mcie-server-rapport-projet.pdf) | [HTML](docs/html/mcie-server-rapport-projet.html) | [PROJET.md](PROJET.md) |

Régénérer : `python3 docs/outils/schemas.py && python3 docs/outils/theme.py && python3 docs/outils/construire.py && python3 docs/outils/paquets.py` (paquets `python3-markdown`, `python3-pil`, `weasyprint`). Toute la documentation en un fichier : `telechargements/mcie-server-2.0.0-documentation-pdf-html.zip`.

## 6. Arborescence du dépôt

| Dossier | Contenu |
|---|---|
| [`mcie-server/`](mcie-server/) | application (`mcserver/`, Python 3), `install.sh`, service systemd, `systeme/` (outils d'exploitation), `bureau/` (menu, icônes, fonds d'écran), `applis-mcie/` (MCIE ITSM, Supervision, Kanban, Visio, Cloud) |
| [`iso/`](iso/) | kit ISO : `construire-iso.sh`, `menu-demarrage.sh`, `preseed.cfg`, `reponses.cfg.exemple`, `mcie/` (questions, premier démarrage, thème) |
| [`docs/`](docs/) | guides Markdown, HTML, PDF, texte ; images ; outils de génération |
| [`telechargements/`](telechargements/) | zips prêts à l'emploi (moins de 25 Mo chacun), script autonome de fabrication de l'ISO, `SHA256SUMS` |
| [`publier/`](publier/) | publication sur GitHub (Windows et Linux) |
| `.github/workflows/iso.yml` | construction automatique de l'ISO |

## 7. Ports

| Port | Service | Ouvert pour |
|---|---|---|
| **10990/tcp** | portail MCIE Server | zone verte, VPN, réseaux de confiance |
| 22/tcp | SSH | idem (limité à 10 connexions / minute) |
| 139, 445/tcp | Samba | vert, bleu |
| 53, 67, 69, 123 | DNS, DHCP, TFTP, NTP | vert, bleu |
| 51820/udp, 1194 | WireGuard, OpenVPN | tout le monde |
| 80, 443/tcp | web | tout le monde (réglable) |
| 3128/tcp | proxy | vert, bleu |
| 21, 10100-10120/tcp | FTP | réglable |
| 10051/tcp | Zabbix (agents actifs) | vert (réglable) |
| 10181-10186/tcp | applications (GLPI, OCS, Kanboard, Nextcloud, Office, Zabbix) | **127.0.0.1 seulement** : publiées par Apache en 443 |
| 10980, 10970, 10960, 10950, 10940/tcp | MCIE ITSM, Supervision, Kanban, Visio, Cloud | zone choisie (vert par défaut) |
| 3478/tcp+udp, 49160-49400/udp | relais vidéo de MCIE Visio (coturn) | zone choisie |
| 8081, 8444/tcp | Nginx (réglables) | tout le monde (réglable par site) |
| 8080/tcp | Tomcat | **127.0.0.1 seulement** : publié par Apache en 443 |
| 3307/tcp | MariaDB 10.11 | 127.0.0.1 (vert si « accessible depuis le réseau local ») |

MCIE Mail sur la même machine : 10999, 10080, 10443, 10445, 10993, 10025, 10465, 10587 — aucun chevauchement.

## 8. Commandes

```bash
mcie-server --modules                  # état des modules
sudo mcie-config                       # configuration en console
sudo mcie-server --profil passerelle   # installer un profil
sudo mcie-server --apply               # appliquer (réseau / pare-feu : à confirmer sous 3 min, ou --sans-retour)
sudo mcie-server --confirmer           # garder les réglages réseau / pare-feu
sudo mcie-server --diagnostic          # tout vérifier
sudo mcie-reparer                      # réparer
sudo mcie-rapport                      # rapport sans aucun mot de passe
sudo mcie-sauvegarde [--instantanes|--restaurer ID]
sudo mcie-applis etat                  # applications en conteneurs
sudo mcie-applis maj [glpi]            # dernière version maintenant (sinon chaque nuit)
sudo mcie-mise-a-jour                  # dernière version depuis GitHub
mcie-portail                           # adresse du portail
```

## 9. Contribuer, licence, publier

Voir [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md) et [CORRECTIFS.md](CORRECTIFS.md). Signalez un problème avec le fichier de `sudo mcie-rapport`.

**Licence** : [GNU GPL version 3 ou ultérieure](LICENSE) (GPL-3.0-or-later) — la même famille que NethServer et Samba. Vous pouvez utiliser, étudier, modifier et redistribuer MCIE Server ; toute version modifiée diffusée doit rester libre, sous la même licence, avec son code source.

## Publier sur GitHub (mainteneur)

Le dossier [`publier/`](publier/) dépose une nouvelle version dans le profil **mcie-project** avec **Git seulement** (aucun autre outil) :

| Système | Commande |
|---|---|
| Windows | mettre `publier-github.bat`, `publier-github.sh` et `MCIE-Server-2.0.0-Debian13-depot-github-final.zip` dans un même dossier, puis **double-cliquer** sur `publier-github.bat` (il utilise le Git Bash installé avec Git pour Windows) |
| Linux / macOS | `sh publier-github.sh MCIE-Server-2.0.0-Debian13-depot-github-final.zip` |

Le dépôt doit exister (https://github.com/new : propriétaire `mcie-project`, nom `mcie-server`, Public, **sans** README). Le script clone le dépôt, remplace les fichiers par ceux du zip dans un **nouveau commit** (historique conservé), pose l'étiquette `v2.0.0` et pousse. L'étiquette lance le workflow **ISO** : l'ISO est jointe à la **Release** ([iso/ISO-RELEASES.md](iso/ISO-RELEASES.md)) ; les serveurs la voient avec `sudo mcie-mise-a-jour --verifier`.
