# Problèmes rencontrés et correctifs — évolution du projet MCIE Server pour Debian 13

> Ce document retrace les problèmes réellement rencontrés pendant le développement et les essais de la version 2.0.0 (Debian 13 réel en environnement d'essai, Chrome, paquets Debian installés pour de vrai), leur cause et la correction apportée. Il complète le [CHANGELOG](CHANGELOG.md) et le [rapport de projet](docs/pdf/mcie-server-rapport-projet.pdf). Signaler un nouveau problème : [Issues](https://github.com/mcie-project/mcie-server/issues) avec le fichier produit par `sudo mcie-rapport`.

| # | Version | Problème constaté | Cause | Correctif |
|---|---|---|---|---|
| 1 | 2.0.0 | Les boutons des pages des applications MCIE (`/m/mcie_itsm`…) ne faisaient rien | l'adresse des pages de modules n'acceptait pas le souligné | adresses `/m/[a-z0-9_]+` |
| 2 | 2.0.0 | `nginx -t` refusé : « server_tokens directive is duplicate » | Debian 13 met déjà `server_tokens off;` dans `nginx.conf` | la directive n'est plus répétée dans `conf.d/mcie.conf` |
| 3 | 2.0.0 | `nginx -t` refusé : « try_files directive is duplicate » | `snippets/fastcgi-php.conf` contient déjà `try_files` | `try_files` retiré du bloc PHP |
| 4 | 2.0.0 | Nginx refusait de démarrer sur un serveur sans IPv6 | `listen [::]:…` alors que la pile IPv6 est absente ou désactivée | écoute IPv6 seulement si `/proc/net/if_inet6` existe |
| 5 | 2.0.0 | Tomcat : « Cannot start server. Server instance is not configured » | `server.xml` écrit par MCIE Server illisible : le groupe du service est `tomcat`, pas `tomcat10` | droits remis au groupe `tomcat` après chaque écriture |
| 6 | 2.0.0 | Copies `*.avant-mcie` des fichiers de secrets dans `/etc/mcie-server/apps` | la copie de l'original de la distribution s'appliquait aussi aux fichiers propres à MCIE Server | pas de copie pour `/etc/mcie-server/` |
| 7 | 2.0.0 | Retirer le module MariaDB 10.11 aurait pu désinstaller MariaDB 11.8 | le module demandait le paquet `mariadb-client`, dont dépend `mariadb-server` | aucun paquet Debian pour le module 10.11 (tout passe par `podman exec`) |
| 8 | 2.0.0 | Une mise à jour de paquet pouvait demander quoi garder pour `server.xml` | fichiers gérés par `ucf` | `UCF_FORCE_CONFFOLD=1` : les fichiers écrits par MCIE Server sont gardés |
| 9 | 2.0.0 | Avec le dépôt Sury, Debian aurait pu basculer sur PHP 8.5 pour `php-mysql`, `php-cli`… | Sury fournit aussi les paquets génériques `php-*` | priorités APT : PHP 8.4 et les `php-*` génériques restent ceux de Debian |
| 10 | 2.0.0 | Aucune ISO dans la Release GitHub après la publication | la Release n'était créée qu'à la toute fin du workflow (après les contrôles, le téléchargement de la netinst et 15 à 25 minutes de construction) ; l'étiquette pouvait être refusée sans message | workflow refait : Release créée tout de suite avec les téléchargements, ISO ajoutée à la fin, contrôles à part, relance par *Actions › ISO › Run workflow* ; le script de publication s'arrête si l'étiquette est refusée |

## Points ouverts

- **Dépôt Sury** (PHP 7.4 à 8.3 et 8.5), **image MariaDB 10.11** et images des applications d'autres éditeurs : non téléchargés pendant les essais (réseau d'essai fermé) ; PHP 8.4, Apache, Nginx, Tomcat, MariaDB 11.8 et phpMyAdmin ont été installés et essayés pour de vrai. Le choix entre deux serveurs MariaDB dans phpMyAdmin a été vérifié avec une seconde instance sur le port 3307.
- **MariaDB 10.11 accessible depuis le réseau local** : non essayé (publication du port par Podman et pare-feu).
- **ISO 2.0.0** : kit vérifié (images BIOS et UEFI) ; recette prévue sur machine physique et sous VMware Workstation Pro.
