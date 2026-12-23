---
numero: 13
titre: Applications MCIE
sous: MCIE ITSM, MCIE Supervision, MCIE Kanban, MCIE Visio et MCIE Cloud, fournies avec MCIE Server
image: captures/mcie-visio.png
---
# Applications MCIE

MCIE Server {{VERSION}} est livré avec les **applications MCIE** : même charte graphique, même façon de s'installer et de se mettre à jour, aucune dépendance à un éditeur extérieur. Elles sont **copiées avec MCIE Server** (`/usr/share/mcie-server/applis-mcie`) : leur installation ne télécharge rien sur GitHub.

| Application | À quoi elle sert | Inspirée de | Portail |
|---|---|---|---|
| **MCIE ITSM** | assistance (tickets, incidents, demandes), parc, inventaire avec GLPI Agent, contrats, licences, base de connaissances | GLPI | `https://SERVEUR:10980` |
| **MCIE Supervision** | supervision des serveurs, du réseau et des sites (ping, TCP, HTTP, SNMP, agent), alertes, graphiques, cartes | Zabbix | `https://SERVEUR:10970` |
| **MCIE Kanban** | projets en tableaux Kanban : tâches, échéances, chronomètre, automatismes | Kanboard | `https://SERVEUR:10960` |
| **MCIE Visio** | visioconférence dans le navigateur, invités par lien, partage d'écran, tableau blanc | Jitsi Meet | `https://SERVEUR:10950` |
| **MCIE Cloud** | fichiers, partages, liens publics, dossier réseau WebDAV, agendas, contacts, tâches, notes | Nextcloud | `https://SERVEUR:10940` |

Chaque application a **son propre port** : elles cohabitent entre elles, avec le portail MCIE Server (10990) et avec MCIE Mail (10999…). Les applications d'autres éditeurs (GLPI, OCS Inventory, Zabbix, Kanboard, Nextcloud) restent proposées dans le menu **Autres applications** (guide 11) : vous pouvez choisir l'une, l'autre, ou les deux.

![MCIE Visio dans le portail MCIE Server](images/captures/mcie-visio.png)

## 1. Installer

| Méthode | Comment |
|---|---|
| Installateur de l'ISO | profil **Applications MCIE**, ou cases à cocher *Applications et serveurs à installer* |
| Sans questions | `APPLIS=mcie_itsm,mcie_visio` dans `reponses.cfg` |
| Serveur déjà installé | portail › Centre logiciel › *Applications MCIE* › **Installer** |
| En console | `sudo mcie-server --installer-modules mcie_itsm,mcie_cloud` ou `sudo mcie-server --profil mcie` |

À l'installation, MCIE Server :

1. crée le mot de passe initial de l'administrateur `admin` et le garde dans `/etc/mcie-server/apps/mcie-…env` (root seul) ;
2. lance l'installeur de l'application (`install.sh`) avec ce mot de passe, l'organisation et le port ;
3. ouvre le port dans le pare-feu pour la zone choisie (*Accessible depuis* : réseau local par défaut) ;
4. affiche sur la page de l'application : bouton **Ouvrir**, compte, mot de passe initial et état du service.

Changez le mot de passe à la première connexion. Le certificat de départ est auto-signé ; chaque application propose ensuite Let's Encrypt ou votre propre certificat.

## 2. MCIE Visio : le relais vidéo

MCIE Visio installe aussi le relais **coturn** (`mcie-visio-relais`). MCIE Server ouvre pour la zone choisie les ports **3478** (TCP et UDP) et **49160 à 49400** (UDP). Pour des participants sur Internet : renseignez l'**adresse IP publique** dans les réglages, cliquez sur *Mettre à jour*, puis redirigez ces ports et le port 10950 sur la box.

## 3. Mettre à jour

- Bouton **Mettre à jour (version fournie avec MCIE Server)** sur la page de l'application : relance son installeur, qui garde la configuration et les données.
- Quand MCIE Server lui-même est mis à jour (portail › Aide › Mise à jour, ou `sudo mcie-mise-a-jour`), les applications MCIE déjà installées sont **mises à jour automatiquement** avec la version fournie (journal : `/var/log/mcie-server-maj-APPLI.log`).

## 4. Sauvegarde

Le module **Sauvegarde** de MCIE Server lance chaque nuit la sauvegarde propre à chaque application (`mcie-…-sauvegarde`, copie cohérente de sa base), puis enregistre `/etc/mcie-…` et `/var/lib/mcie-…` avec le reste du serveur. Restaurer une seule application : `sudo mcie-…-restaurer FICHIER` (voir le guide de l'application).

## 5. Retirer

Centre logiciel › **Désactiver** (service arrêté) ou **Retirer** (service arrêté et désactivé, port refermé). Les données restent dans `/var/lib/mcie-…` : une réinstallation les retrouve.

## 6. Commandes utiles

| Commande | Rôle |
|---|---|
| `sudo mcie-itsm-diagnostic` (idem pour chaque application) | vérification complète |
| `sudo systemctl status mcie-visio mcie-visio-relais` | état des services |
| `journalctl -u mcie-cloud -n 50` | dernières lignes du journal |
| `sudo mcie-server --installer-modules mcie_kanban` | (ré)installe une application |

Chaque application a son propre guide détaillé (dépôts GitHub `mcie-project/mcie-itsm`, `mcie-supervision`, `mcie-kanban`, `mcie-visio`, `mcie-cloud`).
