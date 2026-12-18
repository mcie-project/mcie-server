# Historique de MCIE Server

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
