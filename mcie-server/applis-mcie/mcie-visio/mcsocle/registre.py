# -*- coding: utf-8 -*-
"""Socle MCIE : registre des objets, réglages et points d'extension remplis par chaque application (dossier appli/)."""

PROFILS = {"admin": "Administrateur", "utilisateur": "Utilisateur"}
PROFIL_DEFAUT = "utilisateur"
EQUIPE = ("admin",)           # profils proposés quand un champ demande un membre de l'équipe
OBJETS = {}
# points d'extension, par clé d'objet
CONTROLES = {}                # f(u, d, donnees, avant, i) avant l'enregistrement
APRES = {}                    # f(u, i, d, avant) après l'enregistrement
FILTRES = {}                  # f(u) -> (sql, arguments) : lignes visibles
DETAILS = {}                  # f(u, i, fiche) -> dict ajouté à la fiche
ENRICHIR = {}                 # f(u, lignes) : colonnes calculées d'une liste
CASCADE = {}                  # requêtes lancées à la suppression (?1 = id)
USAGES = []                   # (table visée, table, colonne, libellé)
TACHES = []                   # (nom, secondes, fonction)
CHEMINS = []                  # (expression, fonction(gestion, correspondance)) hors /api
ACCES_DOC = {}                # objet -> f(u, i, ecrire)
RECHERCHES = []               # f(u, texte) -> [dict(url, nom, type, plus)]
MOI = []                      # f(u) -> dict ajouté à la réponse « moi »
DEMARRAGE = []                # fonctions lancées avec le serveur
CSP = {"media-src": "'self' blob:", "connect-src": "'self'"}
CHOIX = {}                    # f(u, q) -> (sql, arguments) : limite les listes de choix
SAUVER_DOCUMENTS = True       # faux quand les fichiers sont trop volumineux pour une archive quotidienne
PREMIERE_FOIS = []            # fonctions lancées à la création de la base

PARAMS = {
    "organisation": "Martins & Cie", "url": "", "accueil": "", "session_heures": 12, "taille_max_mo": 50, "sauvegarde_auto": 1, "sauvegarde_garder": 14,
    "smtp_actif": 0, "smtp_hote": "", "smtp_port": 587, "smtp_securite": "starttls", "smtp_user": "", "smtp_mdp": "", "smtp_de": "", "smtp_verifier": 1,
    "ldap_actif": 0, "ldap_modele": "synology", "ldap_uri": "", "ldap_base": "", "ldap_dn": "", "ldap_mdp": "", "ldap_filtre": "(objectClass=person)",
    "ldap_login": "uid", "ldap_nom": "sn", "ldap_prenom": "givenName", "ldap_mail": "mail", "ldap_profil": "", "ldap_verifier": 1, "ldap_starttls": 0,
}
SECRETS = ["smtp_mdp", "ldap_mdp"]
SQL_TYPES = {"int": "INTEGER", "bool": "INTEGER", "ref": "INTEGER", "money": "REAL"}
COLONNES_PLUS = {"utilisateur": ["mdp_hash TEXT", "totp TEXT", "totp_actif INTEGER DEFAULT 0", "dn TEXT", "prefs TEXT"]}
SQL = ["""
CREATE TABLE IF NOT EXISTS param(cle TEXT PRIMARY KEY, valeur TEXT);
CREATE TABLE IF NOT EXISTS session(jeton TEXT PRIMARY KEY, utilisateur_id INTEGER NOT NULL, csrf TEXT, cree REAL, vu REAL, ip TEXT, agent TEXT);
CREATE TABLE IF NOT EXISTS jeton_api(id INTEGER PRIMARY KEY, nom TEXT, empreinte TEXT UNIQUE, utilisateur_id INTEGER, cree TEXT, vu TEXT);
CREATE TABLE IF NOT EXISTS membre(groupe_id INTEGER, utilisateur_id INTEGER, PRIMARY KEY(groupe_id, utilisateur_id));
CREATE TABLE IF NOT EXISTS document(id INTEGER PRIMARY KEY, objet TEXT, objet_id INTEGER, nom TEXT, fichier TEXT, taille INTEGER, mime TEXT, auteur_id INTEGER, date TEXT);
CREATE INDEX IF NOT EXISTS i_doc ON document(objet, objet_id);
CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY, date TEXT, utilisateur_id INTEGER, auteur TEXT, objet TEXT, objet_id INTEGER, action TEXT, detail TEXT, ip TEXT);
CREATE INDEX IF NOT EXISTS i_journal ON journal(objet, objet_id);
CREATE TABLE IF NOT EXISTS courriel(id INTEGER PRIMARY KEY, date TEXT, a TEXT, sujet TEXT, corps TEXT, piece TEXT, etat TEXT DEFAULT 'attente', essais INTEGER DEFAULT 0, prochain REAL DEFAULT 0, erreur TEXT);
CREATE TABLE IF NOT EXISTS notif(id INTEGER PRIMARY KEY, utilisateur_id INTEGER, date TEXT, texte TEXT, url TEXT, lu INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS i_notif ON notif(utilisateur_id, lu);
"""]


def c(nom, lib, typ="text", **kw):
    d = {"nom": nom, "lib": lib, "type": typ}
    d.update(kw)
    return d


def ref(nom, lib, vers, **kw):
    return c(nom, lib, "ref", vers=vers, **kw)


def sel(nom, lib, options, **kw):
    return c(nom, lib, "select", options=[list(o) if isinstance(o, tuple) else [o, o] for o in options], **kw)


def objet(cle, lib, libs, champs, lire=None, ecrire=("admin",), tri="nom", titre="nom", table=None, **kw):
    OBJETS[cle] = dict(cle=cle, table=table or cle, lib=lib, libs=libs, champs=champs, lire=lire or tuple(PROFILS), ecrire=ecrire, tri=tri, titre=titre, **kw)


NOTE = c("commentaire", "Commentaire", "textarea")


def comptes(plus=(), groupe_plus=(), lire=("admin",), ecrire=("admin",)):
    """Objets communs « utilisateur » et « groupe » ; appelé par l'application une fois ses profils connus."""
    objet("utilisateur", "Utilisateur", "Utilisateurs", [
        c("login", "Identifiant", requis=1, liste=1), c("nom", "Nom", liste=1), c("prenom", "Prénom", liste=1), c("mail", "Adresse e-mail", "email", liste=1),
        sel("profil", "Profil", list(PROFILS.items()), requis=1, liste=1, defaut=PROFIL_DEFAUT), c("actif", "Compte actif", "bool", liste=1, defaut=1), *plus,
        c("source", "Origine du compte", lecture=1, liste=1), c("derniere_connexion", "Dernière connexion", "datetime", lecture=1, liste=1),
        c("mdp", "Nouveau mot de passe", "password", aide="12 caractères minimum ; laisser vide pour ne pas le changer"),
        c("doit_changer", "Doit changer son mot de passe à la prochaine connexion", "bool"), NOTE], lire=lire, ecrire=ecrire, titre="login", journal=1)
    objet("groupe", "Groupe", "Groupes", [c("nom", "Nom", requis=1, liste=1), c("mail", "Adresse e-mail du groupe", "email", liste=1), *groupe_plus, NOTE], lire=lire, ecrire=ecrire, journal=1)
    CASCADE["utilisateur"] = ["DELETE FROM membre WHERE utilisateur_id=?1", "DELETE FROM session WHERE utilisateur_id=?1", "DELETE FROM jeton_api WHERE utilisateur_id=?1", "DELETE FROM notif WHERE utilisateur_id=?1"]
    CASCADE["groupe"] = ["DELETE FROM membre WHERE groupe_id=?1"]
