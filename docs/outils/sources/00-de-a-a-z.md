---
numero: 0
titre: MCIE Server de A à Z
sous: Le parcours complet en 10 étapes, de la machine vide au serveur d'infrastructure en service
image: 01-architecture.svg
---
# MCIE Server de A à Z

**MCIE Server {{VERSION}}** transforme un PC, un mini-PC, un portable ou une machine virtuelle en **serveur d'infrastructure** sous **Debian 13 « trixie »** : partages de fichiers, comptes et annuaire (jusqu'au contrôleur de domaine Active Directory), pare-feu et passerelle Internet, DNS et DHCP, VPN, sites web (Apache, Nginx, Tomcat, PHP 7.4 à 8.5), bases de données (MariaDB 11.8 et 10.11, PostgreSQL, phpMyAdmin), sauvegardes… les cinq **applications MCIE** (ITSM, Supervision, Kanban, Visio, Cloud) et, au choix, cinq applications d'autres éditeurs en dernière version (GLPI, OCS Inventory, Zabbix, Kanboard, Nextcloud Hub). Tout se pilote depuis un **portail web** en français, sur le port **10990**. C'est le successeur libre de **NethServer 7**, dans le même esprit que **MCIE Mail** (même graphisme, même installation, mêmes outils).

![Architecture de MCIE Server](images/01-architecture.svg)

## 1. Le parcours en 10 étapes

| Étape | Quoi | Guide |
|---|---|---|
| 1 | Fabriquer ou télécharger l'ISO MCIE Server, la copier sur une clé USB | 9 |
| 2 | Démarrer sur la clé : menu MCIE, choisir **serveur** ou **bureau graphique** | 1 |
| 3 | Répondre aux questions : **profil** de modules, **applications** à installer, domaine, nom complet | 1, 11, 13 |
| 4 | Premier démarrage : tout s'installe seul (5 à 20 minutes) | 1 |
| 5 | Ouvrir `https://IP:10990`, compte `admin` / `admin`, choisir son mot de passe | 2 |
| 6 | **Assistant de démarrage** : nom, zones du réseau, certificat, 2FA | 2 |
| 7 | Annuaire et **dossiers partagés** : comptes, groupes, droits | 4 |
| 8 | Réseau : pare-feu, DHCP / DNS, VPN, proxy | 3, 5 |
| 9 | Services : web, bases, FTP, impression, XMPP ; Nginx, Tomcat, PHP 7.4 à 8.5, MariaDB 10.11, phpMyAdmin | 6, 12 |
| 10 | **Sauvegarde**, mises à jour, supervision, sécurité | 7, 8 |
| + | Applications MCIE : ITSM, Supervision, Kanban, Visio, Cloud | 13 |
| + | Autres applications : GLPI, OCS Inventory, Zabbix, Kanboard, Nextcloud | 11 |

## 2. Les profils

Au moment de l'installation (ou plus tard dans le **Centre logiciel**), un profil installe d'un coup les modules utiles :

| Profil | Modules |
|---|---|
| Serveur de fichiers | comptes, partages, heure, sauvegarde, fail2ban, antivirus, statistiques, mises à jour |
| Passerelle et pare-feu | pare-feu + NAT, DNS / DHCP, VPN, proxy, bouclier anti-menaces, fail2ban, heure |
| Contrôleur de domaine | Samba AD, partages, heure, DNS / DHCP, sauvegarde |
| Serveur web | Apache + PHP 8.4, MariaDB, FTP, sauvegarde, fail2ban, bouclier |
| Serveurs web complets | Apache, Nginx, Tomcat, PHP 8.4 (autres versions au choix), MariaDB 11.8 et 10.11, phpMyAdmin, FTP, sauvegarde |
| Tout-en-un (PME / école) | fichiers + passerelle + VPN + web + sauvegarde + antivirus + impression |
| Applications MCIE | MCIE ITSM, Supervision, Kanban, Visio, Cloud (fournies avec MCIE Server), sauvegarde |
| Applications d'autres éditeurs | GLPI, OCS Inventory, Zabbix 8.0 LTS, Kanboard, Nextcloud Hub (+ Office), avec serveur web et conteneurs |

Les applications peuvent aussi être cochées une à une pendant l'installation, quel que soit le profil (guides 11 et 13).

Dans tous les cas, l'installation pose aussi le **socle** : pare-feu, fail2ban, heure réseau, statistiques, mises à jour de sécurité automatiques et sauvegarde.

## 3. Les règles d'or

> **Un seul endroit pour régler** : le portail. Les fichiers générés portent la mention « Généré par MCIE Server » ; une modification à la main serait écrasée à la prochaine application.

> **Rien n'est cassé sans retour possible** : chaque fichier est vérifié avant d'être utilisé, l'ancien est remis en cas d'erreur, et le réseau / pare-feu reviennent seuls à l'état précédent si vous ne confirmez pas sous 3 minutes.

> **Sauvegardez hors du serveur** : un disque USB ou un NAS, et une copie du mot de passe de sauvegarde (`/etc/mcie-server/restic.mdp`) **ailleurs**.

- Le portail n'est visible que depuis le réseau local (zone verte), le VPN et les **réseaux de confiance**.
- Changez le mot de passe `admin` dès la première connexion (c'est obligatoire) et activez la **double authentification**.
- N'ouvrez sur la box que les ports nécessaires (VPN, web) : jamais le 10990, ni SSH, ni Samba.

## 4. Où trouver quoi

| Besoin | Où |
|---|---|
| Adresse du portail | à l'écran de connexion du serveur, ou `mcie-portail` |
| Configurer en console (sans navigateur) | `sudo mcie-config` |
| Liste des modules | `mcie-server --modules` |
| Vérifier tout | portail › Diagnostic, ou `sudo mcie-server --diagnostic` |
| Réparer | `sudo mcie-reparer` |
| Rapport pour une demande d'aide | `sudo mcie-rapport` (aucun mot de passe dedans) |
| Mettre à jour MCIE Server | portail › Aide › Mise à jour, ou `sudo mcie-mise-a-jour` |
| Guides | portail › Aide › Documentation ; `/usr/share/doc/mcie-server` |
