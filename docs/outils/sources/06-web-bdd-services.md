---
numero: 6
titre: Web, bases de données et autres services
sous: Apache et proxy inverse, Let's Encrypt, MariaDB et PostgreSQL, FTP, impression, messagerie instantanée, conteneurs, MCIE Mail
image: captures/web.png
---
# Web, bases de données et autres services

## 1. Serveur web (Apache)

![Serveur web et proxy inverse](images/captures/web.png)

### 1.1 Sites

*Sites web* › Ajouter :

| Champ | Exemple |
|---|---|
| Nom du site | `www.inframcie.fr` |
| Autres noms | `inframcie.fr` |
| Dossier | vide → `/var/www/vhosts/www.inframcie.fr` (une page d'accueil MCIE y est posée) |
| PHP | oui (PHP-FPM de Debian 13) |
| HTTPS | oui : certificat Let's Encrypt du site s'il existe, sinon celui du serveur |
| Accessible depuis | tout le monde, réseau local, réseau local + invités |

Réglages : HTTP/2, redirection HTTP → HTTPS, HSTS, page par défaut.

Déposer les fichiers : SFTP (compte avec accès SSH), FTP (module FTP), ou un partage Samba pointant sur le dossier.

### 1.2 Proxy inverse

Publier une application interne sous un nom public, en HTTPS :

| Nom public | Adresse interne |
|---|---|
| `nas.inframcie.fr` | `https://192.168.0.2:5001` (DSM Synology) |
| `cloud.inframcie.fr` | `http://127.0.0.1:8080` (Nextcloud en conteneur) |

Options : WebSocket, vérification du certificat de la cible, accès limité au réseau local.

### 1.3 Certificats Let's Encrypt

*Système › Certificats* :

1. Enregistrements DNS **A** des noms vers votre adresse publique ; box : port **80** (et 443) vers le serveur.
2. Noms séparés par des virgules (`serveur.inframcie.fr, www.inframcie.fr, nas.inframcie.fr`), e-mail hors du serveur › **Demander le certificat**.
3. Si le premier nom est celui du serveur, le certificat devient **celui de tout le serveur** (portail, FTPS, XMPP). Le renouvellement est automatique (`certbot.timer`).

Vous avez déjà un certificat ? **Importer** avec les boutons *Parcourir…* (certificat PEM avec sa chaîne, clé privée) : MCIE vérifie qu'ils vont ensemble.

## 2. Bases de données

![Bases de données](images/captures/bdd.png)

MariaDB et / ou PostgreSQL. *Bases et comptes* › Ajouter : nom, moteur, compte (vide = même nom), mot de passe (vide = généré, affiché dans la liste), connexion depuis le réseau local. Les bases sont **exportées avant chaque sauvegarde** (`mariadb-dump`, `pg_dumpall`).

```bash
sudo mariadb                      # console MariaDB (root par socket)
sudo -u postgres psql             # console PostgreSQL
```

## 3. FTP (vsftpd)

Comptes locaux enfermés dans leur dossier, **FTPS obligatoire** par défaut, ports passifs **10100-10120** (dans la plage MCIE), liste des comptes autorisés, accès anonyme en lecture facultatif (`/srv/ftp`). Les comptes « fichiers seulement » (sans shell) peuvent se connecter.

## 4. Impression (CUPS)

Imprimantes partagées en IPP (Linux, macOS) et via Samba (Windows). Administration : `https://serveur:631` depuis le réseau local.

## 5. Messagerie instantanée (Prosody XMPP)

Domaine XMPP (vide : celui du serveur), salons `conference.inframcie.fr`, fédération facultative. *Comptes* › Ajouter `serge` → `serge@inframcie.fr`. Clients : Conversations (Android), Monal (iPhone, Mac), Gajim (Windows, Linux).

## 6. Conteneurs (Podman)

Nginx, Tomcat, les versions de PHP 7.4 à 8.5, MariaDB 10.11 et phpMyAdmin ont leur guide : **guide 12**. Les applications MCIE (ITSM, Supervision, Kanban, Visio, Cloud) sont fournies avec MCIE Server (guide 13) ; GLPI, OCS Inventory, Zabbix, Kanboard et Nextcloud (avec Office) sont installés **tout prêts** par le groupe *Autres applications* (guide 11). Pour d'autres applications (Mattermost, Uptime Kuma…) :

```bash
sudo podman run -d --name uptime -p 8081:3001 docker.io/louislam/uptime-kuma:1
```

Puis : proxy inverse `uptime.inframcie.fr` → `http://127.0.0.1:8081`. La page *Conteneurs* liste, démarre et arrête les conteneurs.

## 7. Messagerie (MCIE Mail)

La messagerie complète (Postfix, Dovecot, Rspamd, webmail, LDAP Synology) est le rôle de **MCIE Mail**, projet frère. La page *Messagerie (MCIE Mail)* le détecte sur ce serveur et ouvre son portail ; sinon renseignez son adresse (`https://mail.inframcie.fr:10999`). Les deux peuvent cohabiter sur la même machine.
