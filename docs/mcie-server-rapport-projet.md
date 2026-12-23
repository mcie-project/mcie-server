> **MCIE Server 2.0.0** · Rapport de projet · 23 décembre 2026 · [PDF](pdf/mcie-server-rapport-projet.pdf) · [HTML](html/mcie-server-rapport-projet.html)

# MCIE Server pour Debian 13 — explication complète du projet

> Document de présentation destiné aux **administrateurs Linux** et à la communauté systèmes et réseaux : **pourquoi** le projet existe, **comment** il est construit, **ce qu'il modifie** sur Debian 13 et **comment l'exploiter**.
> Mode d'emploi pas à pas : les guides ([HTML](docs/html/index.html) · [PDF](docs/pdf/)) ; résumé : [README](README.md).

## 1. Pourquoi MCIE Server

NethServer 7 a longtemps été la solution simple pour monter un serveur de PME ou d'école : partages, annuaire, pare-feu, VPN, web, sauvegarde, le tout depuis un navigateur. Il repose sur **CentOS 7**, sans mises à jour de sécurité depuis juin 2024. Son successeur NethServer 8 a changé de modèle (conteneurs sur un cluster), plus lourd pour un petit site.

**MCIE Server** reprend l'esprit de NethServer 7 sur **Debian 13 « trixie »**, avec la même méthode que **MCIE Mail** :

- une **ISO** qui installe le système et l'application sans question technique (menu de démarrage MCIE, choix serveur ou bureau graphique, profil de modules) ;
- un **portail web** en français qui **génère** la configuration de chaque service à partir d'un seul fichier JSON, la **vérifie** avec l'outil du service et l'**applique** ;
- des **outils d'exploitation** en ligne de commande (diagnostic, réparation, rapport, mise à jour depuis GitHub) ;
- une **documentation complète** (PDF, HTML, Markdown), utilisable comme support de cours (BTS SIO / SISR).

| Principe | Conséquence |
|---|---|
| Debian d'abord | uniquement des paquets Debian officiels ; pas de dépôt tiers ; Podman pour le reste |
| Python 3 sans dépendance | l'application n'utilise que la bibliothèque standard : rien à `pip install` |
| Configuration générée, jamais éditée à la main | `config.json` → fichiers des services, avec l'en-tête « Généré par MCIE Server » |
| Vérifier avant d'appliquer | `nft -c`, `testparm`, `dnsmasq --test`, `apachectl configtest`, `squid -k parse`, `fail2ban-client -t`, `sshd -t`… ; ancien fichier remis en cas d'erreur |
| Ne jamais couper l'accès | réseau et pare-feu : retour arrière automatique sans confirmation sous 3 minutes ; portail et SSH toujours ouverts pour la zone verte et les réseaux de confiance |
| Réversible | originaux gardés (`.avant-mcie`), module désactivable sans perte de données |
| Lisible | scripts `sh` POSIX commentés en français ; aucun binaire |

## 2. Architecture

![Architecture](images/01-architecture.svg)

| Fichier (`mcie-server/mcserver/`) | Rôle |
|---|---|
| `core.py` | configuration, validation des saisies, exécution des commandes (jamais de shell), tâches de fond, mots de passe PBKDF2, TOTP, audit |
| `modules.py` | **catalogue déclaratif** des 30 modules : paquets, services, ports et zones, champs des formulaires et des listes |
| `gen.py` | **générateurs** : nftables, Samba, dnsmasq, WireGuard, OpenVPN, Apache, MariaDB, PostgreSQL, Squid, Suricata, bouclier, fail2ban, restic, ClamAV, chrony, vsftpd, NUT, snmpd, CUPS, Prosody, vnStat, unattended-upgrades, système (nom, hosts, résolveur, SSH, sysctl, journald), réseau (`/etc/network/interfaces`) |
| `serveurs.py` | **2.0** : PHP 7.4 à 8.5 (dépôt Sury et priorités APT), Nginx, Tomcat, MariaDB 10.11 en conteneur, phpMyAdmin, installation et mise à jour des applications MCIE embarquées (`applis-mcie/`) |
| `applis.py` | **applications** GLPI, OCS Inventory, Zabbix, Kanboard, Nextcloud : unités Quadlet (pods Podman), bases MariaDB dédiées, secrets générés, hôtes virtuels HTTPS, script `mcie-applis` (état, mise à jour, finalisation de Nextcloud, export des bases) |
| `apply.py` | écriture atomique → commandes préalables → vérification → retour à l'ancien contenu ou redémarrage des services ; retour arrière programmé (`systemd-run`) ; installation / retrait des modules |
| `comptes.py` | utilisateurs et groupes : Linux + Samba, Samba AD DC (`samba-tool`), annuaire distant (`ldapsearch`, `net ads join`) |
| `certificats.py` | auto-signé, Let's Encrypt (webroot ou autonome, crochet de renouvellement), import vérifié |
| `checks.py` | diagnostic de bout en bout, réparation |
| `pages.py`, `formulaires.py`, `ui.py` | portail : pages, formulaires et tableaux produits à partir du catalogue, thème high-tech commun à MCIE Mail |
| `server.py` | HTTPS, sessions, CSRF, 2FA, limitation des tentatives, réseaux de confiance, en-têtes de sécurité (CSP stricte), alertes e-mail |

## 3. L'application d'un réglage

![Application sûre](images/02-application.svg)

1. L'administrateur enregistre : seul `config.json` change ; un bandeau propose d'appliquer.
2. `apply.lots()` établit l'ordre : système, réseau, heure, annuaire, partages, DNS/DHCP, VPN, web, bases… et le **pare-feu en dernier** (il ouvre les ports de tous les modules actifs).
3. Pour chaque lot : fichiers écrits, commandes préalables (`a2enmod`, PKI OpenVPN, règles Suricata), vérification ; échec → anciens fichiers remis, message explicite ; succès → commandes finales et redémarrage.
4. Lots sensibles (réseau, pare-feu) : copie dans `/var/lib/mcie-server/retour/DATE/`, minuteur `mcie-retour` (180 s) qui lance `mcie-server --retour-arriere` sauf confirmation.

## 3 bis. Les applications de gestion

Le module *Conteneurs* sert de socle à cinq applications : **GLPI**, **OCS Inventory**, **Zabbix 8.0 LTS**, **Kanboard** et **Nextcloud Hub** (avec Redis, cron, MariaDB et Nextcloud Office). Choix techniques :

- **images officielles** des éditeurs, en dernière version (`latest` ou dernière LTS pour Zabbix) : rien n'est figé dans l'ISO, les images sont téléchargées au premier démarrage ; `podman-auto-update.timer` les met à jour chaque nuit ;
- **Podman + Quadlet** plutôt que Docker : pas de démon, unités systemd natives (`/etc/containers/systemd/mcie-*.pod|.container`), démarrage avec le serveur ;
- **une base MariaDB par application**, dans son pod, pour n'interférer ni avec le module *Bases de données* ni avec MCIE Mail ;
- conteneurs liés à `127.0.0.1` seulement, **publiés par Apache** en HTTPS sous leur propre nom, avec le même contrôle d'accès par zone que le reste du portail ;
- choix possible **pendant l'installation de l'ISO** (question à cases à cocher, `APPLIS=` dans `reponses.cfg`, `mcie_applis=` au démarrage) ou plus tard (profil *Applications de gestion*, Centre logiciel) ; les modules requis (*Serveur web*, *Conteneurs*) sont ajoutés d'office.

## 3 ter. Version 2.0 : applications MCIE et serveurs web

- **Applications MCIE** (ITSM, Supervision, Kanban, Visio, Cloud) : copiées avec MCIE Server dans `/usr/share/mcie-server/applis-mcie`, installées par leur propre `install.sh` (Python 3 et SQLite, service systemd, HTTPS sur leur port : 10980, 10970, 10960, 10950, 10940). MCIE Server crée le mot de passe initial, ouvre les ports, affiche les identifiants, met à jour les applications installées quand il est lui-même mis à jour et les inclut dans la sauvegarde. MCIE Scolarité est un projet à part, non incluse.
- **PHP multi-versions** : un PHP-FPM par version (`/run/php/phpX.Y-fpm.sock`), version choisie par site Apache ou Nginx. 8.4 vient de Debian ; 7.4, 8.0 à 8.3 et 8.5 du dépôt d'Ondřej Surý, ajouté seulement à la demande, avec des priorités qui gardent PHP 8.4 et les paquets génériques de Debian.
- **Nginx** et **Tomcat** : paquets Debian 13 ; Nginx cohabite avec Apache sur d'autres ports, Tomcat écoute sur 127.0.0.1 et Apache le publie en HTTPS.
- **MariaDB 10.11** : Debian 13 n'ayant que la 11.8, la 10.11 LTS tourne dans le conteneur officiel MariaDB (Podman Quadlet), port 3307, exportée chaque nuit avec les autres bases.
- **phpMyAdmin** : paquet Debian sans base de configuration, configuré par MCIE Server pour proposer les deux MariaDB.

## 4. Fichiers modifiés sur le système

| Domaine | Fichiers |
|---|---|
| Système | `/etc/hostname`, bloc MCIE de `/etc/hosts`, `/etc/resolv.conf`, `/etc/ssh/sshd_config.d/50-mcie.conf`, `/etc/sysctl.d/60-mcie.conf`, `/etc/systemd/journald.conf.d/60-mcie.conf` |
| Réseau (si demandé) | `/etc/network/interfaces`, `/etc/ppp/peers/mcie-dsl` |
| Pare-feu | `/etc/nftables.conf` (table `inet mcie`), `/var/lib/mcie-server/bouclier.nft` |
| Samba | `/etc/samba/smb.conf` (sauf AD : ligne `include`), `/etc/samba/mcie-partages.conf`, `/etc/krb5.conf` |
| DNS / DHCP | `/etc/dnsmasq.d/mcie.conf` |
| VPN | `/etc/wireguard/wg0.conf`, `/etc/openvpn/server/mcie.conf`, `/etc/openvpn/mcie-pki/`, clés dans `/etc/mcie-server/vpn/` |
| Web | `/etc/apache2/sites-available/mcie.conf`, `000-mcie-defaut.conf`, `conf-available/mcie.conf` |
| Bases | `/etc/mysql/mariadb.conf.d/60-mcie.cnf`, `conf.d/60-mcie.conf` et bloc MCIE de `pg_hba.conf` |
| Proxy, IPS | `/etc/squid/squid.conf` + listes, surcharge systemd de `suricata.service` |
| fail2ban | `/etc/fail2ban/jail.d/mcie.local`, `filter.d/mcie-admin.conf` |
| PHP | `/etc/php/X.Y/{fpm,cli}/conf.d/90-mcie.ini`, `/etc/apt/sources.list.d/mcie-sury-php.sources` et `/etc/apt/preferences.d/mcie-sury-php` (si une version hors Debian est cochée) |
| Nginx | `/etc/nginx/conf.d/mcie.conf` (le site Debian par défaut est retiré) |
| Tomcat | `/etc/tomcatN/server.xml`, `tomcat-users.xml`, `/etc/systemd/system/tomcatN.service.d/mcie.conf`, `/etc/apache2/sites-available/mcie-tomcat.conf` |
| MariaDB 10.11 | `/etc/containers/systemd/mcie-mariadb10-db.container`, `/etc/mcie-server/apps/mariadb10.env` et `.sql`, `/usr/local/sbin/mcie-mariadb10`, données dans `/var/lib/mcie-server/mariadb10` |
| phpMyAdmin | `/etc/phpmyadmin/conf.d/mcie.php`, `/etc/apache2/conf-available/mcie-phpmyadmin.conf` |
| Applications MCIE | `/usr/share/mcie-server/applis-mcie/`, `/etc/mcie-server/apps/mcie-*.env` ; chaque application gère `/etc/mcie-…`, `/opt/mcie-…`, `/var/lib/mcie-…` |
| Applications | `/etc/containers/systemd/mcie-*.pod` et `.container`, `/etc/mcie-server/apps/*.env` (secrets, root seul), `/etc/apache2/sites-available/mcie-applis.conf`, `/etc/zabbix/zabbix_agentd.conf.d/mcie.conf`, données dans `/var/lib/mcie-server/apps/` |
| Sauvegarde, antivirus, bouclier | scripts `/usr/local/sbin/mcie-*` + services et minuteurs systemd `mcie-*` |
| Autres | `/etc/chrony/{sources,conf}.d/mcie*`, `/etc/vsftpd.conf`, `/etc/pam.d/mcie-vsftpd`, `/etc/nut/*`, `/etc/snmp/snmpd.conf`, `/etc/prosody/conf.d/mcie.cfg.lua`, `/etc/apt/apt.conf.d/52mcie-unattended`, `/etc/smartd.conf` |

L'original de chaque fichier Debian est gardé une fois : `fichier.avant-mcie`.

## 5. Sécurité du portail

- HTTPS seul (TLS 1.2 minimum), certificat du serveur (auto-signé, autorité locale pour la variante bureau, ou Let's Encrypt).
- Visible seulement depuis la zone verte, le VPN et les réseaux de confiance (contrôle applicatif **et** pare-feu).
- Mot de passe initial `admin` **obligatoirement changé** ; PBKDF2-SHA256 (300 000 itérations) ; TOTP ; 5 échecs = blocage 5 min + journal `MCIE-ECHEC-CONNEXION` lu par fail2ban.
- Jeton CSRF sur chaque formulaire, vérification de l'origine, cookies `HttpOnly; Secure; SameSite=Strict`, CSP sans script en ligne, `X-Frame-Options: DENY`.
- Aucune commande passée par un shell ; toutes les saisies validées par type (adresse, réseau, nom, chemin, port…).
- Journal d'audit de toutes les actions ; rapport (`mcie-rapport`) sans aucun secret.

## 6. L'ISO

L'ISO Debian 13 net install officielle reçoit un `preseed.cfg` (français, comptes et disques demandés), les questions MCIE (type, profil, domaine, nom, e-mail), l'application et ses guides, le bandeau MCIE de l'installateur graphique et un **menu de démarrage MCIE** : fond et couleurs pour isolinux (BIOS), **thème GRUB complet** pour l'UEFI, entrées directes *serveur* et *bureau Xfce*. Au premier démarrage, `install.sh` s'exécute avec les réponses (trois essais si le réseau manque).

![Menu de démarrage UEFI](images/demarrage/menu-uefi.png)

## 7. Exploitation

| Commande | Rôle |
|---|---|
| `mcie-server --modules` | état des modules |
| `sudo mcie-config` | configuration en console |
| `sudo mcie-server --apply` | appliquer |
| `sudo mcie-server --diagnostic` | diagnostic |
| `sudo mcie-reparer` | réparation générale |
| `sudo mcie-rapport` | rapport sans secret |
| `sudo mcie-sauvegarde` | sauvegarder, lister, restaurer |
| `sudo mcie-bouclier` | recharger les listes de menaces |
| `sudo mcie-mise-a-jour` | dernière version depuis GitHub |
| `sudo mcie-energie`, `mcie-ssh`, `mcie-langue`, `mcie-bureau` | serveur jamais en veille, SSH complet, bureau en français, menu et fond d'écran |

## 8. Usage pédagogique (BTS SIO / SISR)

Chaque module correspond à une compétence du référentiel : services réseau (DNS, DHCP, NTP), annuaire (Samba AD, LDAP), partage de ressources et droits, sécurisation (pare-feu par zones, IDS/IPS, fail2ban), VPN, services web et bases, sauvegarde et continuité de service. Les fichiers générés sont lisibles et commentés : l'étudiant voit **la configuration réelle** produite par chaque clic, et peut la comparer à celle de NethServer 7 (guide 10).

## 9. Limites connues et feuille de route

| Prévu | Détail |
|---|---|
| Multi-WAN | deux accès Internet, basculement |
| IPsec (strongSwan) | liaisons avec des routeurs qui ne savent pas faire WireGuard |
| Portail captif | Wi-Fi invités avec page d'accueil |
| Filtrage par catégories | listes de domaines classées |
| OpenLDAP local | troisième fournisseur de comptes |
| Version Rocky Linux | comme MCIE Mail |

## 10. Licence et contact

Dépôt : [github.com/mcie-project/mcie-server](https://github.com/mcie-project/mcie-server) — Serge Martins · Martins & Cie · [inframcie.fr](https://inframcie.fr). Licence : **GNU GPL version 3 ou ultérieure** (fichier [LICENSE](LICENSE)). Raisons du choix : NethServer, Samba, Debian et la plupart des briques utilisées sont sous GPL ; la GPL garantit qu'un MCIE Server modifié et redistribué reste libre, ce qui protège le travail communautaire ; elle est connue des écoles et des administrations.
