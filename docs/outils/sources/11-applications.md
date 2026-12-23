---
numero: 11
titre: Applications d'autres éditeurs
sous: GLPI, OCS Inventory, Zabbix 8.0 LTS, Kanboard et Nextcloud Hub renforcé, dans leur dernière version
image: captures/nextcloud.png
---
# Applications d'autres éditeurs

En plus des applications MCIE (guide 13), MCIE Server installe, publie et met à jour cinq applications de gestion d'autres éditeurs, dans le menu **Autres applications**. Vous pouvez les choisir **pendant l'installation de l'ISO** ou plus tard dans le portail :

| Application | À quoi elle sert | Adresse par défaut |
|---|---|---|
| **GLPI** | parc informatique, assistance (tickets), inventaire natif, contrats, licences | `https://glpi.DOMAINE` |
| **OCS Inventory NG** | inventaire automatique des postes Windows, Linux et macOS par agent, télédéploiement | `https://ocs.DOMAINE/ocsreports` |
| **Zabbix 8.0 LTS** | supervision des serveurs, du réseau, du NAS, des imprimantes ; alertes | `https://zabbix.DOMAINE` |
| **Kanboard** | gestion de projets en tableaux Kanban | `https://kanboard.DOMAINE` |
| **Nextcloud Hub** (renforcé) | fichiers, partage, agendas, contacts, tâches, Deck, notes, **Office en ligne** | `https://cloud.DOMAINE` |

![Nextcloud Hub dans le portail](images/captures/nextcloud.png)

## 1. Toujours la dernière version

- Chaque application utilise **l'image officielle de son éditeur** : `glpi/glpi`, `ocsinventory/ocsinventory-docker-image`, `zabbix/zabbix-server-mysql` + `zabbix/zabbix-web-nginx-mysql`, `kanboard/kanboard`, `nextcloud` (variante Apache), `collabora/code`, `mariadb:lts`, `redis`.
- Rien n'est figé dans l'ISO : l'installation **télécharge la dernière version publiée** le jour où elle a lieu. Une ISO construite aujourd'hui installera donc encore la dernière version dans un an.
- **Chaque nuit**, `podman-auto-update.timer` compare les images au registre et redémarre l'application si une version plus récente existe. Bouton *Mettre à jour maintenant* sur la page de l'application, ou `sudo mcie-applis maj glpi`.
- Zabbix suit la branche **LTS** choisie dans les réglages (8.0 conseillée, 7.0 possible) : les mises à jour mineures sont automatiques, le passage à une nouvelle LTS est un choix explicite.

## 2. Les choisir pendant l'installation

Après le choix du **profil**, l'installateur affiche *Applications à installer (dernières versions)* : cochez avec la **barre d'espace**, validez avec *Entrée*. Le profil **Applications d'autres éditeurs** les coche toutes.

| Méthode | Comment |
|---|---|
| Installateur | question *Applications à installer* (cases à cocher) |
| Sans questions | `APPLIS=glpi,ocs,zabbix,kanboard,nextcloud` dans `reponses.cfg` |
| Ligne de démarrage | `mcie_applis=glpi,nextcloud` (touche *Tab* ou *e* au menu) |
| Serveur déjà installé | portail › Assistant › profil *Applications d'autres éditeurs*, ou Centre logiciel › *Installer* |
| En console | `sudo sh install.sh --applis glpi,zabbix` ou `sudo mcie-server --installer-modules nextcloud` |

Les applications sont installées au **premier démarrage**, après MCIE Server (comptez 5 à 15 minutes de plus selon la connexion). Les modules nécessaires — **Serveur web** et **Conteneurs** — sont ajoutés automatiquement.

## 3. Comment c'est construit

![Applications dans le Centre logiciel](images/captures/centre.png)

- **Podman + Quadlet** : chaque application est un groupe de conteneurs (*pod*) géré par systemd (`mcie-glpi-pod`, `mcie-nextcloud-pod`…), démarré avec le serveur, redémarré en cas de panne.
- **Une base MariaDB par application**, dans son propre conteneur : aucune interférence avec le module *Bases de données* ni avec MCIE Mail.
- **Mots de passe générés** au premier passage, gardés dans `/etc/mcie-server/apps/APPLI.env` (lisibles par root seul) et affichés sur la page de l'application.
- **Données** dans `/var/lib/mcie-server/apps/APPLI/` ; elles restent en place si vous retirez l'application.
- **Publication HTTPS** par Apache (proxy inverse) sous son propre nom, avec le certificat du serveur ou un certificat Let's Encrypt pour ce nom. Les conteneurs n'écoutent que sur `127.0.0.1` : on n'y accède que par Apache.
- **Accès** réglable par application : réseau local (par défaut), réseau local + invités, ou tout le monde (Nextcloud, pour les téléphones).
- **Pare-feu** : les conteneurs peuvent sortir sur Internet (téléchargements, mises à jour) ; vers le serveur, ils n'atteignent que le DNS et l'agent Zabbix.
- **Sauvegarde** : la sauvegarde restic de la nuit exporte d'abord chaque base (`/var/backups/mcie-bdd/appli-*.sql`), puis sauvegarde les fichiers des applications et leurs secrets.

| Application | Port local | Services systemd |
|---|---|---|
| GLPI | 10181 | `mcie-glpi-pod` |
| OCS Inventory | 10182 | `mcie-ocs-pod` |
| Kanboard | 10183 | `mcie-kanboard` |
| Nextcloud / Office | 10184 / 10185 | `mcie-nextcloud-pod` |
| Zabbix | 10186 (+ 10051 ouvert au réseau local pour les agents) | `mcie-zabbix-pod`, `zabbix-agent` |

## 4. Avant de commencer : les noms DNS

Chaque application a son propre nom (`glpi.inframcie.fr`, `cloud.inframcie.fr`…). Il doit désigner l'adresse du serveur :

- dans le **DNS local** (module *DNS et DHCP* › Enregistrements, ou le DNS du NAS) pour le réseau local ;
- chez votre **hébergeur DNS** pour un accès depuis Internet (Nextcloud), avec la redirection du port 443 sur la box.

Ensuite : portail › **Certificats** › Let's Encrypt pour ces noms. Le nom est modifiable dans les réglages de chaque application.

## 5. GLPI

![GLPI](images/captures/glpi.png)

1. Ouvrez `https://glpi.inframcie.fr`. La base est créée et installée automatiquement (dernière version de GLPI).
2. Connectez-vous avec **glpi / glpi** puis changez **tous** les mots de passe par défaut (`glpi`, `tech`, `normal`, `post-only`) : GLPI l'affiche en bandeau tant que ce n'est pas fait.
3. *Configuration › Authentification › Annuaires LDAP* : branchez l'annuaire de MCIE Server (Samba AD) ou celui du NAS Synology pour que les utilisateurs se connectent avec leur compte habituel.
4. *Administration › Inventaire* : activez l'**inventaire natif** ; installez l'agent GLPI sur les postes avec l'adresse `https://glpi.inframcie.fr/front/inventory.php`.
5. Les tâches planifiées de GLPI tournent dans le conteneur (cron intégré).

## 6. OCS Inventory

1. Console : `https://ocs.inframcie.fr/ocsreports`, compte **admin / admin**, à changer immédiatement (*Mon compte*).
2. Agents : installez l'agent OCS sur chaque poste avec le serveur `https://ocs.inframcie.fr/ocsinventory`.
3. GLPI peut récupérer l'inventaire OCS (plugin *OCS Inventory NG* depuis le Marketplace de GLPI) ; l'inventaire natif de GLPI suffit souvent, OCS reste utile pour le télédéploiement et les postes déjà équipés.

## 7. Zabbix 8.0 LTS

![Zabbix](images/captures/zabbix.png)

1. `https://zabbix.inframcie.fr`, compte **Admin / zabbix** (A majuscule) : changez-le dans *Utilisateurs*.
2. Ce serveur est déjà équipé de l'agent Zabbix : dans l'hôte *Zabbix server*, mettez l'interface agent sur **10.88.0.1** port **10050**.
3. Autres machines : agent Zabbix (serveur `serveur.inframcie.fr`) ou **SNMP** (NAS Synology, imprimantes, switchs : activez SNMP dessus, voir le module *SNMP* pour MCIE Server lui-même).
4. Le port **10051** est ouvert au réseau local pour les agents en mode actif.
5. Alertes : *Alertes › Types de média* (e-mail via MCIE Mail ou un relais SMTP).

## 8. Kanboard

`https://kanboard.inframcie.fr`, compte **admin / admin** : changez le mot de passe (*Mon profil*), créez les utilisateurs et les projets. Extensions : dossier `/var/lib/mcie-server/apps/kanboard/plugins`. Authentification LDAP possible (voir la documentation de Kanboard).

## 9. Nextcloud Hub, en version renforcée

Par rapport à un Nextcloud installé « à nu », MCIE Server ajoute :

| Amélioration | Effet |
|---|---|
| **Redis** (mémoire cache et verrous) | pages plus rapides, plus d'erreurs de fichiers verrouillés |
| **APCu** | cache local PHP |
| Tâches de fond par **cron** (conteneur dédié) | partages, nettoyage, notifications à l'heure |
| **MariaDB** dédiée + index manquants ajoutés | base saine dès le départ |
| **Nextcloud Office** (Collabora Online) | éditer Word, Excel, PowerPoint et ODF dans le navigateur, à plusieurs |
| Français, région FR, fenêtre de maintenance la nuit | plus d'avertissements dans *Vue d'ensemble* |
| Applications prêtes | Agenda, Contacts, Tâches, Deck, Notes, double authentification TOTP, dossiers de groupe |
| Quota par défaut | 20 Go par utilisateur (réglable) |
| HTTPS, HSTS, redirections CalDAV / CardDAV | téléphones et clients de synchronisation sans réglage |
| Envois jusqu'à 16 Go, mémoire PHP 1 Go | gros fichiers acceptés |
| Mises à jour automatiques + sauvegarde de la base | rien à surveiller |

1. `https://cloud.inframcie.fr`, compte **admin**, mot de passe affiché sur la page *Nextcloud Hub* du portail.
2. Les réglages ci-dessus s'appliquent en arrière-plan quelques minutes après le premier démarrage (`journalctl -u mcie-finaliser-nextcloud`).
3. Office en ligne : `https://office.inframcie.fr` doit être résolu comme `cloud` (même serveur) ; l'application *Nextcloud Office* est réglée automatiquement.
4. Comptes : *Applications › LDAP user and group backend* pour l'annuaire de MCIE Server ou du NAS.
5. Clients : Nextcloud (Windows, macOS, Linux), applications Android et iPhone ; agendas et contacts en CalDAV / CardDAV (DAVx⁵ sur Android).
6. Commandes : `sudo podman exec -u www-data mcie-nextcloud-app php occ status`.

## 10. Exploitation

```bash
sudo mcie-applis etat                    # conteneurs et état
sudo mcie-applis maj                     # toutes les applications vers la dernière version
sudo mcie-applis maj nextcloud           # une seule
sudo systemctl restart mcie-glpi-pod     # redémarrer GLPI
sudo journalctl -u mcie-nextcloud-pod    # journal
```

Retirer une application (Centre logiciel › *Retirer*) arrête ses conteneurs et supprime ses unités, mais **garde ses données** dans `/var/lib/mcie-server/apps/`.

## 11. Ressources conseillées

| Choix | Mémoire vive | Disque |
|---|---|---|
| MCIE Server seul | 2 Go | 20 Go |
| + GLPI, OCS, Kanboard | + 1,5 Go | + 5 Go |
| + Zabbix | + 1 Go | + 10 Go (historique) |
| + Nextcloud avec Office | + 2 à 3 Go | selon les fichiers des utilisateurs |
| Tout | **8 Go** conseillés | 100 Go et plus |
