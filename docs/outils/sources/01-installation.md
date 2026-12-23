---
numero: 1
titre: Installation
sous: Installer par l'ISO MCIE Server (serveur ou bureau graphique) ou sur un Debian 13 existant, puis se connecter au portail
image: demarrage/menu-uefi.png
---
# Installation

## 1. Matériel

| | Minimum | Conseillé |
|---|---|---|
| Processeur | 64 bits x86-64 (amd64), 2 cœurs | 4 cœurs (IPS, antivirus) |
| Mémoire | 2 Go | 4 Go ; 8 Go avec Suricata + ClamAV |
| Disque | 25 Go | SSD 120 Go et plus ; un **second disque** ou un NAS pour les sauvegardes |
| Réseau | 1 carte | 2 cartes pour une **passerelle** (verte = réseau local, rouge = Internet) |

Machine physique, mini-PC, portable (le capot fermé ne l'endort pas : `mcie-energie`) ou machine virtuelle (Proxmox, VirtualBox, VMware, Hyper-V).

## 2. Méthode A : l'ISO MCIE Server

### 2.1 Préparer la clé USB

1. Téléchargez `mcie-server-{{VERSION}}-debian-13-amd64-netinst.iso` (Releases du dépôt GitHub) ou fabriquez-la (guide 9).
2. Vérifiez-la : `sha256sum -c mcie-server-{{VERSION}}-debian-13-amd64-netinst.iso.sha256`.
3. Copiez-la sur une clé : **Rufus** (mode « DD »), **balenaEtcher**, **Ventoy**, ou `sudo dd if=mcie-server-….iso of=/dev/sdX bs=4M status=progress`.

### 2.2 Le menu de démarrage

Le menu MCIE Server s'affiche en BIOS comme en UEFI, avec le même graphisme que le portail.

![Menu de démarrage UEFI (GRUB, thème MCIE Server)](images/demarrage/menu-uefi.png)

| Entrée | Effet |
|---|---|
| **Installer MCIE Server (assistant graphique)** | l'installateur demande le type (serveur ou bureau) |
| **MCIE Server - serveur (ligne de commande)** | serveur sans interface graphique (le plus léger, conseillé) |
| **MCIE Server - bureau graphique Xfce** | bureau Xfce, Firefox ouvert sur le portail, menu Applications › MCIE Server |
| Installer MCIE Server (assistant texte) | même chose en mode texte |
| Options avancées (Debian) | installation experte, secours |

![Menu de démarrage BIOS (isolinux)](images/demarrage/menu-bios.png)

### 2.3 Les écrans de l'installateur

L'installateur Debian pose ses questions habituelles (langue et clavier déjà réglés en français) :

1. **Nom de la machine** (ex. `serveur`) et **domaine** (ex. `inframcie.fr`).
2. **Mot de passe root**, puis **utilisateur** (il aura `sudo`).
3. **Partitionnement** : « Assisté - utiliser un disque entier » convient ; *aucun disque n'est effacé sans votre accord*.

Juste avant le partitionnement viennent les **questions MCIE Server** :

| Question | Exemple | Remarque |
|---|---|---|
| Type d'installation | serveur | sautée si choisie dans le menu |
| Profil | Serveur de fichiers | modifiable ensuite (Centre logiciel) |
| Applications et serveurs à installer | MCIE ITSM, Nginx | cases à cocher (barre d'espace) : applications MCIE (guide 13), Nginx, Tomcat, MariaDB 10.11, phpMyAdmin (guide 12), GLPI, OCS Inventory, Zabbix, Kanboard, Nextcloud (guide 11) |
| Domaine de l'organisation | `inframcie.fr` | vide = plus tard |
| Nom complet du serveur | `serveur.inframcie.fr` | proposé à partir du nom de la machine |
| E-mail Let's Encrypt | `vous@gmail.com` | facultatif |

### 2.4 Le premier démarrage

Au premier démarrage, le service `mcie-premier-demarrage` installe MCIE Server, le profil choisi, les applications cochées (dernières versions téléchargées ce jour-là) et le socle (pare-feu, fail2ban, heure, statistiques, mises à jour, sauvegarde). Comptez 5 à 20 minutes selon la connexion.

```bash
sudo tail -f /var/log/mcie-installation.log      # suivre l'installation
mcie-portail                                      # adresse du portail
```

En cas d'échec (réseau absent…), un nouvel essai a lieu au démarrage suivant (3 essais).

## 3. Méthode B : sur un Debian 13 existant

```bash
sudo apt-get install -y unzip
unzip mcie-server-{{VERSION}}-debian13.zip
cd mcie-server-{{VERSION}}
sudo sh install.sh                                           # portail + socle
sudo sh install.sh --profil fichiers                         # … et un profil
sudo sh install.sh --hostname serveur.inframcie.fr --domaine inframcie.fr --profil complet
```

| Option | Effet |
|---|---|
| `--minimal` | portail seul, aucun module |
| `--profil P` | `fichiers`, `passerelle`, `ad`, `web`, `complet` ou `applis` |
| `--applis A,B` | applications : `glpi`, `ocs`, `zabbix`, `kanboard`, `nextcloud` (dernières versions) |
| `--hostname`, `--domaine` | nom complet et domaine, sans question |
| `MCIESERVER_ADMIN_PASSWORD=…` | mot de passe admin choisi d'avance (12 caractères min.) |

`install.sh` **met toujours à jour** une version déjà installée : la configuration est conservée, l'ancienne version est archivée dans `/var/lib/mcie-server/avant-maj-*.tar.gz`.

> MCIE Mail déjà installé sur la machine ? MCIE Server le détecte et **ne remplace pas son pare-feu**. Les ports ne se chevauchent pas (MCIE Server : 10990 ; MCIE Mail : 10999, 10443, 10445…).

## 4. Première connexion

1. Depuis un ordinateur du réseau local : `https://IP-DU-SERVEUR:10990` (acceptez l'alerte du certificat auto-signé, ou demandez un certificat Let's Encrypt ensuite).
2. Identifiant **admin**, mot de passe **admin** : la page vous fait aussitôt choisir votre mot de passe (12 caractères minimum, saisi deux fois, avec le petit œil pour voir ce que vous tapez).
3. Vous arrivez sur l'**assistant de démarrage** (guide 2).

![Page de connexion](images/captures/connexion.png)

## 5. Ce qui est installé

| Élément | Emplacement |
|---|---|
| Application | `/opt/mcie-server/mcserver` (Python 3, bibliothèque standard seulement) |
| Configuration | `/etc/mcie-server/config.json` (root seul) |
| Données, audit, retours arrière | `/var/lib/mcie-server/` |
| Certificat du serveur | `/etc/ssl/mcie-server/serveur.crt` et `.key` |
| Service | `mcie-server-admin.service` (port 10990) |
| Commandes | `mcie-server`, `mcie-config`, `mcie-portail`, `mcie-reparer`, `mcie-rapport`, `mcie-mise-a-jour`, `mcie-energie`, `mcie-ssh`, `mcie-bureau` |
| Guides | `/usr/share/doc/mcie-server` |
