---
numero: 12
titre: Serveurs web, PHP et bases de données
sous: Apache, Nginx, Tomcat, PHP 7.4 à 8.5, MariaDB 11.8 et 10.11, phpMyAdmin
image: captures/php.png
---
# Serveurs web, PHP et bases de données

MCIE Server {{VERSION}} regroupe dans le menu **Serveurs web et bases** tout ce qu'il faut pour héberger des sites et des applications web, des plus récentes aux plus anciennes :

| Module | Ce qu'il installe | Origine | Où |
|---|---|---|---|
| **Apache** | Apache 2.4 : sites (hôtes virtuels), proxy inverse, HTTPS Let's Encrypt | Debian 13 | ports 80 et 443 |
| **Nginx** | Nginx 1.26 : sites, PHP, proxy inverse, WebSocket | Debian 13 | ports 8081 et 8444 (réglables) |
| **Tomcat** | Tomcat 10.1 ou 11 (Java 21), gestionnaire web | Debian 13 | `https://tomcat.DOMAINE` (par Apache) |
| **PHP** | PHP-FPM 7.4, 8.0, 8.1, 8.2, 8.3, 8.4, 8.5 côte à côte | 8.4 : Debian 13 ; autres : dépôt Sury | un socket par version |
| **MariaDB 11.8 et PostgreSQL** | bases et comptes | Debian 13 | 3306 et 5432 |
| **MariaDB 10.11 LTS** | pour les applications pas encore prêtes pour la 11.8 | image officielle MariaDB, en conteneur | port 3307 |
| **phpMyAdmin** | gestion de MariaDB dans le navigateur | Debian 13 | `https://SERVEUR/phpmyadmin` |

![Le module PHP : sept versions côte à côte](images/captures/php.png)

Profil **Serveurs web complets** (installateur ou Assistant) : Apache, Nginx, Tomcat, PHP 8.4, MariaDB 11.8 et 10.11, phpMyAdmin, FTP, sauvegarde, fail2ban et bouclier d'un coup. En console : `sudo mcie-server --profil webcomplet`.

## 1. PHP de 7.4 à 8.5

### Choisir les versions

1. Portail › **Serveurs web et bases › PHP 7.4 à 8.5** › *Réglages* : cochez les versions voulues, choisissez la **version par défaut**, *Enregistrer*.
2. Cliquez sur **Installer les versions cochées** : MCIE Server ajoute ce qu'il faut, installe `php8.x-fpm` et les extensions courantes (`mysql`, `curl`, `gd`, `intl`, `mbstring`, `xml`, `zip`, `bcmath`, `opcache`), puis applique.
3. Le tableau *Versions de PHP* affiche l'état de chaque PHP-FPM et son socket.

Extensions en plus (pour toutes les versions) : champ *Extensions supplémentaires*, par exemple `ldap soap pgsql apcu redis imagick`. Réglages communs écrits dans `/etc/php/X.Y/fpm/conf.d/90-mcie.ini` : `memory_limit`, `upload_max_filesize`, `post_max_size`, `max_execution_time`, fuseau horaire du serveur, `expose_php = Off`.

### D'où viennent les versions

| Version | Origine | Support de sécurité du projet PHP |
|---|---|---|
| 7.4 | dépôt Sury | **terminé** (nov. 2022) |
| 8.0 | dépôt Sury | **terminé** (nov. 2023) |
| 8.1 | dépôt Sury | **terminé** (déc. 2025) |
| 8.2 | dépôt Sury | jusqu'à fin 2026 |
| 8.3 | dépôt Sury | jusqu'à fin 2027 |
| **8.4** | **Debian 13** | jusqu'à fin 2028 (correctifs Debian) |
| 8.5 | dépôt Sury | jusqu'à fin 2029 |

Debian 13 ne contient que PHP 8.4. Les autres versions viennent du dépôt d'**Ondřej Surý** (`packages.sury.org`), le mainteneur PHP de Debian : c'est un **dépôt tiers**, reconnu et très utilisé, mais pas un dépôt officiel Debian. MCIE Server ne l'ajoute **que si vous cochez une version autre que 8.4**, avec sa clé de signature, et pose des **priorités** (`/etc/apt/preferences.d/mcie-sury-php`) pour que **PHP 8.4 et les paquets génériques `php-*` restent ceux de Debian**.

> **PHP 7.4, 8.0 et 8.1 ne reçoivent plus de correctifs de sécurité.** Gardez-les pour une ancienne application qui ne fonctionne pas autrement, accessible depuis le réseau local seulement, et prévoyez sa migration.

### Choisir la version d'un site

Dans **Apache › Sites web** et **Nginx › Sites Nginx**, le champ **PHP** propose : *sans PHP*, *version par défaut* ou une version précise. Chaque site parle à son PHP-FPM par son socket : `/run/php/php7.4-fpm.sock`, `/run/php/php8.5-fpm.sock`… Une version demandée mais pas installée est remplacée par la version par défaut.

En ligne de commande : `php` lance la version par défaut, `php7.4`, `php8.2`… une version précise. `sudo update-alternatives --config php` est fait pour vous par le portail.

## 2. Apache

Rien ne change par rapport aux versions précédentes (guide 6), sauf le choix de la version de PHP par site. Apache garde les ports **80 et 443**, les certificats Let's Encrypt et le proxy inverse, et publie aussi Tomcat et phpMyAdmin.

## 3. Nginx

Nginx et Apache cohabitent : Nginx écoute par défaut sur **8081 (HTTP)** et **8444 (HTTPS)**. Sans Apache, vous pouvez lui donner 80 et 443.

| Type de site | Champs à remplir |
|---|---|
| pages et PHP | *Nom du site*, *Dossier* (vide : `/var/www/nginx/NOM`), *PHP* |
| proxy inverse | *Nom du site*, *proxy inverse vers* (ex. `http://127.0.0.1:3000`) ; WebSocket compris |

- *HTTPS* : certificat Let's Encrypt du nom s'il existe, sinon celui du serveur ; *Rediriger HTTP vers HTTPS* dans les réglages.
- *Accessible depuis* : tout le monde, réseau local, réseau local et invités (règles `allow` / `deny`).
- Les fichiers cachés (`.env`, `.git`…) sont refusés.
- Fichier généré : `/etc/nginx/conf.d/mcie.conf`, vérifié par `nginx -t` avant d'être utilisé. Vos propres fichiers peuvent aller dans `/etc/nginx/sites-enabled/` : MCIE Server n'y touche pas (il retire seulement le site Debian par défaut).

## 4. Tomcat

1. **Serveurs web et bases › Tomcat** : version **10.1** (Jakarta EE 10) ou **11** (Jakarta EE 11), nom DNS (vide : `tomcat.DOMAINE`), mémoire maximale de Java, gestionnaire web.
2. *Appliquer* : Tomcat écoute sur `127.0.0.1:8080` seulement ; **Apache le publie en HTTPS** sous son nom, avec les zones d'accès choisies.
3. Déployez une application : déposez le `.war` dans `/var/lib/tomcat10/webapps/` (déploiement automatique), ou utilisez le **gestionnaire** `https://tomcat.DOMAINE/manager/html` — compte `admin`, mot de passe affiché dans le portail.

Fichiers écrits par MCIE Server : `server.xml` (connecteur local, adresse publique HTTPS transmise aux applications), `tomcat-users.xml`, et la mémoire de Java dans `/etc/systemd/system/tomcat10.service.d/mcie.conf`. Journaux : `/var/log/tomcat10/`.

## 5. MariaDB 10.11 LTS

Debian 13 fournit **MariaDB 11.8**. Certaines applications anciennes demandent encore la **10.x** : le module **MariaDB 10.11** la fait tourner **dans un conteneur** (image officielle `docker.io/library/mariadb:10.11`, Podman), à côté de la 11.8 :

| | MariaDB 11.8 (Debian) | MariaDB 10.11 (conteneur) |
|---|---|---|
| Connexion | `localhost` (socket) ou 127.0.0.1:3306 | **127.0.0.1, port 3307** |
| Comptes et bases | module *MariaDB 11.8 et PostgreSQL* | liste *Bases et comptes* du module 10.11 |
| Compte root | `sudo mariadb` | mot de passe affiché dans le portail ; `sudo mcie-mariadb10 console` |
| Mises à jour | Debian | chaque nuit (dernière 10.11), ou *Mettre à jour maintenant* |
| Sauvegarde | export chaque nuit dans `/var/backups/mcie-bdd` | idem (`appli-mariadb10.sql`) |

- Données : `/var/lib/mcie-server/mariadb10`. Support de la 10.11 : jusqu'en février 2028.
- *Accessible depuis le réseau local* : publie le port 3307 au-delà de 127.0.0.1 et l'ouvre dans le pare-feu pour la zone verte.
- Une application installée sur ce serveur se connecte avec l'hôte **127.0.0.1** et le port **3307** (pas `localhost`, qui désignerait le socket de la 11.8).

## 6. phpMyAdmin

Le module installe phpMyAdmin 5.2 de Debian 13 **sans base de configuration** et le publie par Apache : `https://SERVEUR/phpmyadmin/`.

- La page de connexion propose une liste **Serveur** : *MariaDB 11.8 (Debian, ce serveur)* et, si le module est installé, *MariaDB 10.11 (conteneur)*.
- Connexion avec un compte MariaDB (ceux créés dans le portail, ou root de la 10.11). Les connexions sans mot de passe sont refusées.
- HTTPS obligatoire ; accès réservé aux zones choisies (réseau local par défaut) ; les dossiers internes (`libraries`, `templates`, `setup`) sont fermés.

![Connexion à MariaDB 10.11 depuis phpMyAdmin](images/captures/phpmyadmin.png)

## 7. En cas de problème

| Symptôme | Vérification |
|---|---|
| « version non installée » sur un site | PHP › *Installer les versions cochées* ; Diagnostic signale les paquets manquants |
| `apt-get update` refuse le dépôt Sury | accès Internet à `packages.sury.org` ; supprimez `/etc/apt/sources.list.d/mcie-sury-php.sources` pour revenir à PHP 8.4 seul |
| Nginx ne démarre pas | ports déjà pris (Apache sur 80/443) : changez les ports du module ; `sudo nginx -t` |
| Tomcat : page 503 | `sudo systemctl status tomcat10`, `/var/log/tomcat10/catalina.out` ; mémoire de Java trop faible |
| MariaDB 10.11 ne répond pas | `sudo podman logs mcie-mariadb10-db` ; `sudo mcie-applis etat` |
| phpMyAdmin : accès refusé | compte et serveur choisis ; adresse de votre poste dans la zone autorisée |
