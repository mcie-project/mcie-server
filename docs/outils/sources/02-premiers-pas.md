---
numero: 2
titre: Premiers pas dans le portail
sous: Tableau de bord, assistant de démarrage, Centre logiciel, application des réglages avec retour arrière, sécurité de l'administration
image: captures/tableau-de-bord.png
---
# Premiers pas dans le portail

## 1. L'écran

Le menu de gauche regroupe toutes les pages : **Pilotage**, **Système**, **Annuaire et fichiers**, **Réseau et sécurité**, **Services**, **Exploitation**, **Administration**, **Aide**. Les modules non installés ou inactifs apparaissent en grisé.

![Tableau de bord](images/captures/tableau-de-bord.png)

Le **tableau de bord** montre d'un coup d'œil : l'état de chaque service, la charge, la mémoire, les disques, la température, les interfaces réseau avec leur zone, les modules actifs.

## 2. L'assistant de démarrage

![Assistant de démarrage et profils](images/captures/assistant.png)

Sept étapes, chacune avec sa pastille (vert = faite, orange = à faire) :

1. **Nom et domaine** : nom complet (`serveur.inframcie.fr`), domaine, **DNS amont** (mettez votre NAS en premier, ex. `192.168.0.2`), fuseau, e-mail des alertes.
2. **Zones du réseau** : quelle carte est le réseau local (vert), laquelle est Internet (rouge) — guide 3.
3. **Certificat** : Let's Encrypt pour un cadenas sans alerte.
4. **Sécurité de l'administration** : mot de passe personnel et double authentification.
5. **Modules** : un profil d'un clic, ou à la carte dans le Centre logiciel.
6. **Sauvegarde**.
7. **Appliquer**.

## 3. Le Centre logiciel

![Centre logiciel](images/captures/centre.png)

Chaque module a sa carte : description, équivalent NethServer 7, état et bouton :

| Bouton | Effet |
|---|---|
| **Installer** | installe les paquets Debian (apt), active le module et applique sa configuration ; le déroulement s'affiche en direct |
| **Désactiver** | arrête ses services ; rien n'est effacé |
| **Activer** | le remet en service |
| **Retirer** | désinstalle les paquets ; les données (partages, sites, bases) restent sur le disque |

## 4. Régler, puis appliquer

Chaque page de module a la même forme : un cadre **Réglages** (formulaire) et des **listes** (partages, plages DHCP, sites, redirections…) avec **Ajouter**, **Modifier**, **Supprimer**. Un enregistrement ne touche pas encore au système : un bandeau propose **Appliquer maintenant**.

![Appliquer : aperçu des fichiers écrits](images/captures/appliquer.png)

L'application suit toujours le même chemin :

![Application sûre des réglages](images/02-application.svg)

1. **Génération** des fichiers à partir de la configuration (`/etc/mcie-server/config.json`).
2. **Écriture** atomique ; l'original de Debian est gardé une fois pour toutes (`fichier.avant-mcie`).
3. **Vérification** par l'outil du service : `nft -c`, `testparm`, `dnsmasq --test`, `apachectl configtest`, `squid -k parse`, `fail2ban-client -t`, `sshd -t`, `prosodyctl check config`, `wg-quick strip`.
4. **En cas d'erreur** : l'ancien fichier est remis immédiatement et le message explique la ligne refusée.
5. **Sinon** : commandes finales (dossiers, comptes, bases) et redémarrage des services.

### 4.1 Le retour arrière automatique (réseau et pare-feu)

Une erreur sur le réseau ou le pare-feu peut couper l'accès au serveur. Pour ces deux lots, MCIE Server copie l'état précédent et programme un **retour automatique dans 3 minutes**. Un bandeau orange s'affiche avec un compte à rebours :

- **Garder ces réglages** : vous avez toujours accès, tout va bien.
- **Revenir en arrière** : retour immédiat.
- **Rien** (accès perdu) : le minuteur `mcie-retour` remet tout en place seul.

En console : `sudo mcie-server --confirmer`.

## 5. Sécuriser l'administration

![Comptes admin et double authentification](images/captures/securite.png)

- **Mot de passe** : 12 caractères minimum ; changement dans *Administration › Comptes admin et 2FA*.
- **Double authentification** : scannez le QR code avec Aegis, FreeOTP ou Google Authenticator, saisissez le code à 6 chiffres. Ensuite la connexion demande le code.
- **Plusieurs administrateurs** : un compte par personne ; toutes les actions sont tracées dans le **Journal d'audit**.
- **Réseaux de confiance** (*Réglages du serveur*) : seules ces adresses et la zone verte voient le portail et SSH.
- **5 échecs en 5 minutes** bloquent l'adresse ; fail2ban la bannit ensuite (prison `mcie-admin`).

## 6. En console

Le portail n'est pas indispensable : `sudo mcie-config` pose les questions essentielles (nom, domaine, DNS, interface Internet, profil) puis applique.

```bash
mcie-server --modules                       # état des modules
sudo mcie-server --profil passerelle        # installer un profil
sudo mcie-server --apply                    # appliquer la configuration
sudo mcie-server --diagnostic               # tout vérifier
```
