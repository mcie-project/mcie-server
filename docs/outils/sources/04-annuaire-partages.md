---
numero: 4
titre: Annuaire et dossiers partagés
sous: Comptes locaux, contrôleur de domaine Active Directory (Samba AD DC), annuaire distant Synology ou AD, partages Samba et droits
image: captures/partages.png
---
# Annuaire et dossiers partagés

## 1. Choisir le fournisseur de comptes

*Annuaire et fichiers › Fournisseur de comptes* :

| Mode | Pour qui | Ce qui se passe |
|---|---|---|
| **Comptes locaux (Linux + Samba)** | petite structure, pas de domaine Windows | chaque compte est un utilisateur Linux et Samba ; groupes Linux |
| **Contrôleur de domaine Active Directory** | parc Windows à joindre au domaine, GPO | le serveur devient **Samba AD DC** : Kerberos, LDAP, DNS du domaine, partages |
| **Annuaire distant** | les comptes existent déjà (LDAP du NAS Synology, AD) | lecture des comptes ; pour un AD, le serveur **rejoint** le domaine (winbind) |

> Choisissez avant de créer des comptes : passer d'un mode à l'autre ne transfère pas les comptes.

## 2. Comptes et groupes

![Utilisateurs et groupes](images/captures/utilisateurs.png)

- **Nouveau compte** : identifiant (minuscules), prénom et nom, e-mail, mot de passe (proposé au hasard), groupes à cocher.
- Sur chaque ligne : **Désactiver / Activer**, **Mot de passe**, **Supprimer** (le dossier personnel est conservé).
- **Groupes** : créer, supprimer, ajouter ou retirer un membre.
- Règles : longueur minimale du mot de passe (10 par défaut), lettres + chiffres ou symboles ; accès SSH des nouveaux comptes (non par défaut : *fichiers seulement*).

En mode annuaire distant, la page est en **lecture seule** : les comptes se gèrent sur le NAS ou le contrôleur de domaine.

## 3. Créer un domaine Active Directory

1. *Fournisseur de comptes* › mode **Contrôleur de domaine**, domaine **dédié** (ex. `ad.inframcie.fr`, jamais le domaine public), nom NetBIOS (ex. `INFRAMCIE`) › Enregistrer.
2. Module **Heure réseau** actif (Kerberos exige une heure juste).
3. Cadre *Créer le domaine Active Directory* : mot de passe du compte `Administrator` (8 caractères, majuscules, minuscules, chiffres) › **Créer le domaine**.
4. MCIE Server arrête les services Samba autonomes, provisionne le domaine (`samba-tool domain provision --use-rfc2307`), configure Kerberos et démarre `samba-ad-dc`. Le **DNS local** (dnsmasq) passe en DHCP seul : c'est Samba qui sert le DNS, avec transfert vers vos DNS amont.
5. Sur les postes : DNS = adresse du serveur, puis *Paramètres › Système › Domaine* → `ad.inframcie.fr`, compte `Administrator`.

Outils Windows **RSAT** (Utilisateurs et ordinateurs Active Directory, GPO) : ils fonctionnent avec Samba AD.

## 4. Annuaire distant (NAS Synology ou AD existant)

| Champ | NAS Synology (LDAP Server) | Active Directory |
|---|---|---|
| Adresse | `ldap://192.168.0.2` ou `ldaps://nas.inframcie.fr` | `ldap://dc1.ad.inframcie.fr` |
| Base DN | `dc=inframcie,dc=fr` | `dc=ad,dc=inframcie,dc=fr` |
| Compte de lecture | `uid=root,cn=users,dc=inframcie,dc=fr` | `CN=lecture,CN=Users,DC=ad,…` |
| Domaine AD (realm) | vide | `ad.inframcie.fr` |

Bouton **Tester la connexion** ; pour un AD : **Joindre le domaine** (compte administrateur du domaine), puis les partages utilisent les comptes et groupes AD.

## 5. Dossiers partagés

![Dossiers partagés](images/captures/partages.png)

| Champ | Exemple | Remarque |
|---|---|---|
| Nom | `comptabilite` | nom réseau : `\\serveur\comptabilite` |
| Dossier | vide → `/srv/partages/comptabilite` | créé avec le groupe et les droits `2770` |
| Groupe propriétaire | `compta` | les fichiers créés appartiennent à ce groupe |
| Lecture et écriture | vide → le groupe propriétaire ; ou `serge, @direction` | `@` = groupe |
| Lecture seule | `@direction` | |
| Accès invité | non | sans mot de passe : à réserver au dossier « public » |
| Corbeille réseau | oui | les fichiers supprimés vont dans `.corbeille/UTILISATEUR` |
| Visible | oui | sinon partage caché |
| Versions précédentes | non | onglet « Versions précédentes » de Windows (instantanés Btrfs / LVM) |

Réglages communs : groupe de travail, **dossier personnel** de chaque utilisateur (`\\serveur\identifiant`), version SMB minimale (SMB1 toujours refusé), chiffrement SMB, optimisations macOS.

### 5.1 Se connecter

| Système | Adresse |
|---|---|
| Windows | Explorateur › `\\serveur.inframcie.fr\comptabilite` (ou *Connecter un lecteur réseau*) |
| macOS | Finder › Aller › Se connecter au serveur › `smb://serveur.inframcie.fr/comptabilite` |
| Linux | `smb://serveur.inframcie.fr/comptabilite` dans le gestionnaire de fichiers |

```bash
sudo smbstatus                              # qui est connecté, fichiers ouverts
testparm -s                                 # configuration Samba vue par Samba
```
