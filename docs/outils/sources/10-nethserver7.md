---
numero: 10
titre: NethServer 7 → MCIE Server
sous: Toutes les fonctions de NethServer 7, leur équivalent dans MCIE Server sous Debian 13, et ce qui a été amélioré
image: captures/centre.png
---
# NethServer 7 → MCIE Server

NethServer 7 était une distribution serveur fondée sur CentOS 7, administrée par un portail web (Server Manager, puis Cockpit). CentOS 7 n'a plus de mises à jour de sécurité depuis le 30 juin 2024 : NethServer 7 est en fin de vie. **MCIE Server** reprend son principe — un serveur d'infrastructure complet piloté depuis un navigateur — sur **Debian 13 « trixie »**, avec uniquement des paquets Debian officiels.

> Ce guide sert de **table de correspondance** : pour chaque fonction de NethServer 7, l'équivalent MCIE Server, le paquet Debian utilisé et la page du portail.

## 1. Les fonctions de NethServer 7

### 1.1 Système de base (installé d'office)

| Fonction NethServer 7 | Rôle |
|---|---|
| Tableau de bord (System) | état du système, nom complet (FQDN), alias, DNS amont, date / heure / NTP, organisation |
| Réseau (Network) | interfaces, **rôles** (vert, rouge, bleu, orange), alias, routes statiques, diagnostic ; liens **bond**, **bridge**, **VLAN**, **alias**, **PPPoE** |
| Services | liste des services, état, démarrage / arrêt, accès réseau et ports |
| Certificats | certificats X.509, certificat par défaut, import, **Let's Encrypt** |
| Stockage (Storage) | disques locaux ou distants, **RAID**, **LVM** |
| Réseaux de confiance (Trusted networks) | réseaux autorisés pour le Server Manager et les partages |
| SSH | port, chiffrements faibles, connexion root, mots de passe, groupes autorisés |
| Analyseur de disque (Disk analyzer, duc) | occupation du disque en graphique |
| Paramètres (Settings) | smart host, notifications, limites d'accès au Server Manager, rotation des journaux, politique de mots de passe, shell |
| Journaux (Logs) | journal système filtrable |
| Terminal | shell dans le navigateur |
| Centre logiciel (Software center) | installation des modules, mises à jour (yum-cron) |
| Abonnement (Subscription) | support commercial Nethesis |

### 1.2 Modules (Applications)

| Module NethServer 7 | Technologie |
|---|---|
| Utilisateurs et groupes | OpenLDAP local ou **Samba Active Directory** local, ou annuaire distant (LDAP / AD) |
| Dossiers partagés (Shared folders) | Samba : droits par groupe, corbeille réseau, accès invité |
| Pare-feu / passerelle | Shorewall : zones, NAT, redirections de ports, règles, **multi-WAN**, limitation de débit (QoS), DPI (nDPI) |
| DNS | dnsmasq : enregistrements locaux, alias |
| DHCP et PXE | dnsmasq : plages, réservations, démarrage réseau |
| VPN | OpenVPN (postes nomades et liaisons entre sites), IPsec (Libreswan), L2TP |
| Proxy web | Squid, mode transparent, SSL |
| Filtre web | ufdbGuard : catégories, horaires, listes noires / blanches |
| IPS | Suricata + EveBox (alertes) |
| Bouclier anti-menaces (Threat shield) | listes noires d'IP et de domaines (FireHOL…) |
| Fail2ban | bannissement après échecs (SSH, web, messagerie…) |
| Moniteur de bande passante | ntopng |
| Hotspot | Dedalo / Icaro (portail captif) |
| Serveur web | Apache, hôtes virtuels, PHP (SCL), Let's Encrypt |
| Proxy inverse | Apache ProxyPass |
| Bases de données | MySQL / MariaDB, PostgreSQL, phpMyAdmin |
| Messagerie (Email) | Postfix, Dovecot, **Rspamd**, ClamAV, DKIM, quarantaine |
| Webmail | Roundcube, **WebTop 5**, SOGo |
| Connecteur POP3 / Getmail | relève de boîtes externes |
| Proxy POP3 / SMTP proxy | filtrage du courrier des clients |
| Nextcloud | partage de fichiers web, agendas |
| Collabora Online | édition de documents en ligne |
| Mattermost | discussion d'équipe |
| Chat | ejabberd (XMPP) |
| Antivirus | ClamAV |
| Sauvegarde | configuration + données : Duplicity, **Restic**, rsync ; USB, NFS, CIFS, SFTP, S3, B2, WebDAV |
| Onduleur (UPS) | NUT |
| Statistiques | collectd, graphiques |
| Rapports (Report) | Dante |
| SNMP | net-snmp |
| FTP | vsftpd |
| Serveur de fax | HylaFAX (abandonné) |
| Téléphonie | FreePBX / NethVoice |
| Docker (NethForge) | conteneurs |
| Phone Home | statistiques d'installation |

## 2. Correspondance avec MCIE Server

| NethServer 7 | MCIE Server 1.0 (Debian 13) | Paquets Debian | Page du portail |
|---|---|---|---|
| Tableau de bord | **Tableau de bord** : services, ressources, températures, réseau, modules | — | Pilotage › Tableau de bord |
| Réseau, rôles, bond, bridge, VLAN, alias, PPPoE | **Réseau** : zones vert / rouge / bleu / orange, mêmes types de liens, routes | ifupdown, vlan, ifenslave, bridge-utils, ppp | Système › Réseau |
| Services | **Services** : état, démarrer / arrêter / redémarrer | systemd | Système › Services |
| Certificats + Let's Encrypt | **Certificats** : auto-signé, Let's Encrypt (webroot ou autonome), import avec boutons « Parcourir » | openssl, certbot | Système › Certificats |
| Stockage, RAID, LVM, analyseur | **Stockage et disques** : partitions, RAID logiciel, **santé SMART**, analyseur de disque | smartmontools | Système › Stockage |
| Réseaux de confiance | **Réseaux de confiance** (Réglages du serveur) | nftables | Système › Réglages |
| SSH | **SSH** : port, root, mots de passe, sessions ; limitation anti force brute | openssh-server | Système › SSH |
| Paramètres, smart host, notifications | **Réglages du serveur** : smart host SMTP, e-mail des alertes, surveillance toutes les 10 min | python3 | Système › Réglages |
| Journaux | **Journaux** par service, gravité, recherche | systemd-journald | Exploitation › Journaux |
| Centre logiciel + yum-cron | **Centre logiciel** (installer, activer, désactiver, retirer) + **Mises à jour automatiques** | apt, unattended-upgrades | Pilotage › Centre logiciel |
| Utilisateurs et groupes (OpenLDAP, Samba AD, distant) | **Utilisateurs et groupes** : comptes locaux (Linux + Samba), **Samba AD DC**, annuaire distant (LDAP Synology, AD) | samba, samba-ad-dc, winbind, ldap-utils | Annuaire et fichiers |
| Dossiers partagés | **Dossiers partagés** : droits lecture / écriture par groupe, corbeille, invité, macOS, versions précédentes | samba, samba-vfs-modules | Annuaire et fichiers |
| Pare-feu Shorewall | **Pare-feu et passerelle** nftables : zones, NAT, redirections, règles, limitation de débit, journal | nftables | Réseau et sécurité |
| DNS, DHCP, PXE | **DNS et DHCP** : DNS local, transferts conditionnels (NAS), DHCP, réservations, PXE, blocage pub | dnsmasq | Réseau et sécurité |
| VPN OpenVPN / IPsec | **VPN** : **WireGuard** (QR code) + OpenVPN (fichier .ovpn) | wireguard-tools, openvpn, easy-rsa, qrencode | Réseau et sécurité |
| Proxy web + filtre web | **Proxy web et filtrage** : Squid, transparent, listes, horaires, recherche sécurisée | squid | Réseau et sécurité |
| IPS Suricata + EveBox | **Détection d'intrusion** : IDS ou IPS, règles quotidiennes, alertes dans le portail | suricata, suricata-update | Réseau et sécurité |
| Threat shield | **Bouclier anti-menaces** : FireHOL level 1, Spamhaus DROP, exceptions | nftables, curl | Réseau et sécurité |
| Fail2ban | **fail2ban** : SSH, portail MCIE, Apache, FTP, récidivistes ; débannir en un clic | fail2ban | Réseau et sécurité |
| Serveur web + proxy inverse | **Serveur web et proxy inverse** : hôtes virtuels, PHP-FPM, HTTP/2, HSTS, WebSocket | apache2, php-fpm, certbot | Services |
| MariaDB, PostgreSQL | **Bases de données** : bases et comptes, accès réseau local | mariadb-server, postgresql | Services |
| FTP | **FTP** : FTPS, comptes enfermés, ports passifs 10100-10120 | vsftpd | Services |
| Date / heure | **Heure réseau (NTP)** : serveur de temps du réseau local | chrony | Services |
| Imprimantes | **Impression** : CUPS + partage Samba | cups | Services |
| Chat ejabberd | **Messagerie instantanée** : Prosody XMPP, salons | prosody | Services |
| Docker (NethForge) | **Conteneurs** : Podman (compatible Docker, sans démon root) | podman | Services |
| Nextcloud + Collabora Online | **Nextcloud Hub renforcé** : dernière version, Redis, cron, MariaDB dédiée, Nextcloud Office, mises à jour automatiques | podman (images officielles) | Applications |
| (absent) | **GLPI** dernière version : parc et assistance | podman | Applications |
| (absent) | **OCS Inventory NG** : inventaire des postes | podman | Applications |
| (absent ; ntopng / Cacti à part) | **Zabbix 8.0 LTS** : supervision + agent sur le serveur | podman, zabbix-agent | Applications |
| (absent) | **Kanboard** : projets Kanban | podman | Applications |
| Email, Webmail, Rspamd | **Messagerie (MCIE Mail)** : projet frère MCIE Mail, détecté et ouvert depuis le portail | (MCIE Mail) | Services |
| Sauvegarde (Restic…) | **Sauvegarde** restic chiffrée : USB, SFTP, REST, S3 ; rétention, vérification, restauration | restic, rsync | Exploitation |
| Antivirus | **Antivirus** : analyse planifiée, quarantaine | clamav | Exploitation |
| UPS (NUT) | **Onduleur** : USB, serveur NUT (compatible Synology), client | nut | Exploitation |
| SNMP | **SNMP** v2c et v3 | snmpd | Exploitation |
| Statistiques, ntopng, rapports | **Statistiques et bande passante** : vnStat, capteurs, SMART | vnstat, lm-sensors | Exploitation |

## 3. Ce que MCIE Server fait mieux

- **Debian 13** maintenu jusqu'en 2030 (2028 + LTS), au lieu de CentOS 7 en fin de vie.
- **Application sûre des réglages** : chaque fichier est vérifié avant d'être utilisé (`nft -c`, `testparm`, `dnsmasq --test`, `apachectl configtest`, `squid -k parse`, `fail2ban-client -t`, `sshd -t`, `prosodyctl check`) ; en cas d'erreur, l'ancien fichier est remis aussitôt.
- **Retour arrière automatique** pour le réseau et le pare-feu : si vous perdez l'accès après un changement, tout revient seul au bout de 3 minutes.
- **WireGuard** avec QR code pour les téléphones, en plus d'OpenVPN.
- **Pare-feu nftables** moderne (Shorewall / iptables sont obsolètes) avec limitation anti force brute de SSH.
- **Double authentification (TOTP)** pour les administrateurs, journal d'audit de toutes les actions.
- **Sauvegardes restic chiffrées** avec export automatique des bases de données.
- **Profils prêts à l'emploi** : serveur de fichiers, passerelle, contrôleur de domaine, serveur web, tout-en-un, applications de gestion.
- **Applications MCIE** fournies avec MCIE Server (ITSM, Supervision, Kanban, Visio, Cloud) et **serveurs web complets** (Nginx, Tomcat, PHP 7.4 à 8.5, MariaDB 10.11, phpMyAdmin) ; NethServer 7 se limitait à Apache et aux PHP des Software Collections.
- **Applications d'autres éditeurs intégrées**, choisies dès l'installation de l'ISO et toujours dans leur dernière version : GLPI, OCS Inventory, Zabbix 8.0 LTS, Kanboard, Nextcloud Hub (avec Office) ; NethServer 7 proposait un Nextcloud figé, sans GLPI ni Zabbix.
- **ISO MCIE** : menu de démarrage MCIE (BIOS et UEFI), choix serveur / bureau dès le menu, installation sans question technique.
- **Python 3 sans dépendance**, scripts `sh` lisibles, en français : rien de caché, tout est réversible (fichiers `.avant-mcie`).

## 4. Pas encore dans la version 1.0

| Fonction NethServer 7 | Où en est MCIE Server |
|---|---|
| Multi-WAN (plusieurs accès Internet) | prévu (routes par interface + basculement) |
| IPsec / L2TP | prévu (strongSwan) ; WireGuard et OpenVPN couvrent les mêmes besoins |
| Hotspot (portail captif) | prévu |
| Filtrage web par **catégories** | prévu (listes de domaines déjà disponibles) |
| Inspection HTTPS du proxy | volontairement absent (vie privée, certificats sur les postes) |
| Mattermost | à installer en **conteneur** (Podman) derrière le **proxy inverse** |
| Terminal dans le navigateur | volontairement absent : SSH (et mcie-terminal sur le bureau) |
| Serveur de fax, FreePBX | hors périmètre |
| OpenLDAP local | les comptes locaux et Samba AD couvrent le besoin ; OpenLDAP local prévu |
