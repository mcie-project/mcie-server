# Historique de MCIE Server

## 2.0.0 — 23 décembre 2026

- **Applications MCIE** fournies avec MCIE Server (dossier `applis-mcie/`, rien à télécharger sur GitHub) : **MCIE ITSM** (port 10980), **MCIE Supervision** (10970), **MCIE Kanban** (10960), **MCIE Visio** (10950, relais coturn 3478 et 49160-49400/udp), **MCIE Cloud** (10940). Installation depuis le Centre logiciel, l'ISO ou `--applis mcie_itsm,…` ; mot de passe initial de l'administrateur créé et affiché dans le portail ; ports ouverts pour la zone choisie ; mise à jour par bouton et à chaque mise à jour de MCIE Server ; sauvegarde cohérente de chaque application avec celle du serveur. MCIE Scolarité reste un projet à part et n'est pas incluse.
- **Serveurs web et bases** (nouveau groupe de menu) :
  - **PHP 7.4, 8.0, 8.1, 8.2, 8.3, 8.4 et 8.5** côte à côte, chacun avec son PHP-FPM ; 8.4 de Debian 13, les autres du dépôt d'Ondřej Surý ajouté seulement si on les coche, avec des priorités APT qui laissent PHP 8.4 et les paquets `php-*` à Debian ; version par défaut, extensions et réglages communs ; avertissement pour les versions sans support.
  - **Version de PHP choisie par site** dans Apache et dans Nginx.
  - **Nginx** (Debian 13) : sites, PHP, proxy inverse avec WebSocket, HTTPS, zones d'accès ; cohabite avec Apache (ports 8081 et 8444 par défaut) ; IPv6 seulement si le serveur l'a.
  - **Tomcat 10.1 ou 11** (Debian 13) : connecteur local, publication HTTPS par Apache, gestionnaire web avec compte généré, mémoire de Java réglable.
  - **MariaDB 10.11 LTS** en conteneur officiel (port 3307) à côté de MariaDB 11.8 : bases et comptes depuis le portail, `mcie-mariadb10`, mise à jour chaque nuit, export dans la sauvegarde.
  - **phpMyAdmin** (Debian 13, sans base de configuration) : HTTPS seulement, zones d'accès, choix entre MariaDB 11.8 et 10.11 à la connexion.
- **Profils** : *Serveurs web complets* (`webcomplet`) et *Applications MCIE* (`mcie`) ; GLPI, OCS Inventory, Zabbix, Kanboard et Nextcloud restent disponibles dans le groupe **Autres applications**.
- **ISO** : nouveaux profils et nouvelles cases à cocher ; les applications MCIE et les guides sont copiés dans l'ISO.
- **Documentation** : guide 12 « Serveurs web, PHP et bases de données », guide 13 « Applications MCIE » ; guides 0, 1, 6, 10 et 11 mis à jour.
- Corrections : pages des modules dont le nom contient un souligné, pas de copie `.avant-mcie` des fichiers de secrets, `UCF_FORCE_CONFFOLD` pour garder les fichiers écrits par MCIE Server lors des mises à jour de paquets.

## 1.0.0 — 18 décembre 2026

Première version publique, pour Debian 13 « trixie ».

- **Portail d'administration** (port 10990) : tableau de bord, assistant de démarrage, diagnostic et réparation, Centre logiciel, réglages du serveur, réseau par zones, certificats (auto-signé, Let's Encrypt, import), services, stockage (RAID, SMART, analyseur de disque), SSH, journaux, mises à jour, comptes admin avec double authentification, journal d'audit, documentation, mise à jour depuis GitHub.
- **30 modules** : utilisateurs et groupes (local, Samba AD DC, annuaire distant), dossiers partagés, pare-feu et passerelle (nftables), DNS et DHCP (dnsmasq), VPN (WireGuard + OpenVPN), proxy et filtrage (Squid), détection d'intrusion (Suricata), bouclier anti-menaces, fail2ban, serveur web et proxy inverse (Apache), bases de données (MariaDB, PostgreSQL), FTP, NTP, impression, messagerie instantanée (Prosody), conteneurs (Podman), lien MCIE Mail, sauvegarde (restic), antivirus, onduleur, SNMP, statistiques, mises à jour automatiques ; groupe **Applications** : GLPI, OCS Inventory, Zabbix 8.0 LTS, Kanboard, Nextcloud Hub renforcé (Redis, cron, Nextcloud Office), en conteneurs officiels Podman / Quadlet, toujours dans leur dernière version, publiés en HTTPS, mis à jour chaque nuit, bases exportées par la sauvegarde.
- **Application sûre** : vérification de chaque fichier par l'outil du service, retour immédiat à l'ancien contenu en cas d'erreur, retour arrière automatique du réseau et du pare-feu sans confirmation sous 3 minutes.
- **Profils** : serveur de fichiers, passerelle, contrôleur de domaine, serveur web, tout-en-un, applications de gestion.
- **ISO** : menu de démarrage MCIE (fond et couleurs isolinux, thème GRUB complet), entrées directes serveur / bureau Xfce, questions MCIE (type, profil, **applications à installer** en cases à cocher, domaine, nom, e-mail ; `APPLIS=` et `mcie_applis=` pour une installation sans questions), premier démarrage automatique, bandeau de l'installateur, variante bureau avec autorité locale et Firefox sur le portail.
- **Bureau** : menu Applications › MCIE Server, icônes, raccourcis, fonds d'écran 1920x1080, 1600x1200, 2560x1440, écran de connexion.
- **Licence** : GNU GPL version 3 ou ultérieure (GPL-3.0-or-later).
- **Documentation** : 12 guides (dont le guide 11 « Applications de gestion »), guide complet, rapport de projet (PDF, HTML, Markdown), table de correspondance NethServer 7.
