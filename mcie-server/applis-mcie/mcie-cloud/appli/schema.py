# -*- coding: utf-8 -*-
"""MCIE Cloud : tables, comptes et réglages."""
from mcsocle import registre as S
from mcsocle.registre import NOTE, c, objet

S.PROFILS.clear()
S.PROFILS.update({"admin": "Administrateur", "utilisateur": "Utilisateur"})
S.PROFIL_DEFAUT = "utilisateur"
S.EQUIPE = ("admin", "utilisateur")
S.SAUVER_DOCUMENTS = False
S.PARAMS.update({"accueil": "Vos fichiers, chez vous.", "ldap_profil": "utilisateur", "quota_go": 10, "versions_max": 20, "versions_jours": 90, "corbeille_jours": 30, "liens_actifs": 1, "liens_mdp": 0, "liens_jours_max": 0, "dav_actif": 1, "fichier_max_go": 20})
S.comptes(plus=[c("quota_go", "Espace autorisé (Go)", "int", liste=1, aide="vide = réglage général ; 0 = sans limite")])
S.USAGES += [("utilisateur", "noeud", "proprietaire_id", "Fichiers et dossiers")]
P = "utilisateur_id=?1"
S.CASCADE["utilisateur"] += ["DELETE FROM %s WHERE %s" % (t, P) for t in ("favori", "app_mdp", "partage", "contact", "note", "tache", "agenda_partage")] + [
    "DELETE FROM evenement WHERE agenda_id IN (SELECT id FROM agenda WHERE utilisateur_id=?1)", "DELETE FROM agenda_partage WHERE agenda_id IN (SELECT id FROM agenda WHERE utilisateur_id=?1)", "DELETE FROM agenda WHERE utilisateur_id=?1",
    "UPDATE commentaire SET auteur_id=NULL WHERE auteur_id=?1", "UPDATE activite SET auteur_id=NULL WHERE auteur_id=?1"]
S.CASCADE["groupe"] += ["DELETE FROM partage WHERE groupe_id=?1", "DELETE FROM agenda_partage WHERE groupe_id=?1"]
objet("contact", "Contact", "Contacts", [c("nom", "Nom", requis=1, liste=1), c("prenom", "Prénom", liste=1), c("societe", "Société", liste=1), c("fonction", "Fonction"), c("mail", "Adresse e-mail", "email", liste=1), c("tel", "Téléphone", liste=1), c("mobile", "Mobile", liste=1),
                                         c("adresse", "Adresse", "textarea"), c("anniversaire", "Anniversaire", "date"), NOTE], ecrire=tuple(S.PROFILS), choix_plus="coalesce(prenom,'')")
S.COLONNES_PLUS["contact"] = ["utilisateur_id INTEGER"]
S.SQL.append("""
CREATE TABLE IF NOT EXISTS noeud(id INTEGER PRIMARY KEY AUTOINCREMENT, parent_id INTEGER, proprietaire_id INTEGER NOT NULL, nom TEXT NOT NULL, dossier INTEGER NOT NULL DEFAULT 0, taille INTEGER DEFAULT 0, mime TEXT, blob TEXT, etag TEXT, cree TEXT, modifie TEXT, corbeille TEXT, auteur_id INTEGER);
CREATE INDEX IF NOT EXISTS i_noeud ON noeud(parent_id, corbeille);
CREATE INDEX IF NOT EXISTS i_noeud2 ON noeud(proprietaire_id);
CREATE UNIQUE INDEX IF NOT EXISTS i_noeud3 ON noeud(proprietaire_id, coalesce(parent_id,0), nom COLLATE NOCASE) WHERE corbeille IS NULL;
CREATE TABLE IF NOT EXISTS version(id INTEGER PRIMARY KEY AUTOINCREMENT, noeud_id INTEGER NOT NULL, blob TEXT, taille INTEGER, date TEXT, auteur_id INTEGER);
CREATE INDEX IF NOT EXISTS i_version ON version(noeud_id);
CREATE TABLE IF NOT EXISTS partage(id INTEGER PRIMARY KEY AUTOINCREMENT, noeud_id INTEGER NOT NULL, type TEXT NOT NULL, utilisateur_id INTEGER, groupe_id INTEGER, jeton TEXT UNIQUE, droits TEXT DEFAULT 'lecture', mdp_hash TEXT, expire TEXT, vues INTEGER DEFAULT 0, cree TEXT, auteur_id INTEGER);
CREATE INDEX IF NOT EXISTS i_partage ON partage(noeud_id);
CREATE TABLE IF NOT EXISTS favori(utilisateur_id INTEGER, noeud_id INTEGER, PRIMARY KEY(utilisateur_id, noeud_id));
CREATE TABLE IF NOT EXISTS etiquette(noeud_id INTEGER, nom TEXT, PRIMARY KEY(noeud_id, nom));
CREATE TABLE IF NOT EXISTS commentaire(id INTEGER PRIMARY KEY, noeud_id INTEGER, auteur_id INTEGER, date TEXT, texte TEXT);
CREATE TABLE IF NOT EXISTS activite(id INTEGER PRIMARY KEY, noeud_id INTEGER, proprietaire_id INTEGER, auteur_id INTEGER, auteur TEXT, date TEXT, texte TEXT);
CREATE INDEX IF NOT EXISTS i_act ON activite(noeud_id);
CREATE TABLE IF NOT EXISTS envoi(jeton TEXT PRIMARY KEY, utilisateur_id INTEGER, lien_id INTEGER, parent_id INTEGER, proprietaire_id INTEGER, nom TEXT, taille INTEGER, date REAL);
CREATE TABLE IF NOT EXISTS app_mdp(id INTEGER PRIMARY KEY, utilisateur_id INTEGER NOT NULL, nom TEXT, empreinte TEXT UNIQUE, cree TEXT, vu TEXT);
CREATE TABLE IF NOT EXISTS agenda(id INTEGER PRIMARY KEY AUTOINCREMENT, utilisateur_id INTEGER NOT NULL, nom TEXT NOT NULL, couleur TEXT, jeton TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS agenda_partage(id INTEGER PRIMARY KEY, agenda_id INTEGER, utilisateur_id INTEGER, groupe_id INTEGER, ecrire INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS evenement(id INTEGER PRIMARY KEY AUTOINCREMENT, agenda_id INTEGER NOT NULL, uid TEXT, titre TEXT NOT NULL, lieu TEXT, description TEXT, debut TEXT NOT NULL, fin TEXT NOT NULL, journee INTEGER DEFAULT 0, repetition TEXT, intervalle INTEGER DEFAULT 1, jusque TEXT, rappel INTEGER, rappele TEXT, exclus TEXT DEFAULT '[]', modifie TEXT);
CREATE INDEX IF NOT EXISTS i_evt ON evenement(agenda_id, debut);
CREATE TABLE IF NOT EXISTS tache(id INTEGER PRIMARY KEY AUTOINCREMENT, utilisateur_id INTEGER NOT NULL, liste TEXT, titre TEXT NOT NULL, note TEXT, echeance TEXT, priorite INTEGER DEFAULT 0, faite TEXT, cree TEXT);
CREATE TABLE IF NOT EXISTS note(id INTEGER PRIMARY KEY AUTOINCREMENT, utilisateur_id INTEGER NOT NULL, titre TEXT, texte TEXT, couleur TEXT, epingle INTEGER DEFAULT 0, modifie TEXT);
""")
