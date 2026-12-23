# -*- coding: utf-8 -*-
"""MCIE Visio : tables, comptes et réglages."""
from mcsocle import registre as S

S.PROFILS.clear()
S.PROFILS.update({"admin": "Administrateur", "organisateur": "Organisateur", "participant": "Participant"})
S.PROFIL_DEFAUT = "organisateur"
S.EQUIPE = ("admin", "organisateur")
S.PARAMS.update({"accueil": "Vos réunions en ligne.", "ldap_profil": "organisateur", "participants_max": 8, "invites_actifs": 1, "rappel_minutes": 10, "fichiers_jours": 30, "conserver_mois": 12,
                 "stun": "", "turn_actif": 1, "turn_hote": "", "turn_port": 3478})
S.comptes()
S.CSP["media-src"] = "'self' blob:"
S.USAGES += [("utilisateur", "reunion", "proprietaire_id", "Réunions")]
S.CASCADE["utilisateur"] += ["DELETE FROM invitation WHERE utilisateur_id=?1", "UPDATE presence SET utilisateur_id=NULL WHERE utilisateur_id=?1", "UPDATE message SET auteur_id=NULL WHERE auteur_id=?1"]
S.CASCADE["groupe"] += ["DELETE FROM invitation WHERE groupe_id=?1"]
S.SQL.append("""
CREATE TABLE IF NOT EXISTS reunion(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, nom TEXT NOT NULL, description TEXT, proprietaire_id INTEGER NOT NULL, type TEXT NOT NULL, debut TEXT, duree INTEGER,
  mdp_hash TEXT, attente TEXT DEFAULT 'invites', invites INTEGER DEFAULT 1, muet INTEGER DEFAULT 0, annulee INTEGER DEFAULT 0, revision INTEGER DEFAULT 0, rappel INTEGER DEFAULT 0, notes TEXT DEFAULT '', tableau TEXT DEFAULT '[]', cree TEXT, modifie TEXT);
CREATE TABLE IF NOT EXISTS invitation(id INTEGER PRIMARY KEY, reunion_id INTEGER NOT NULL, utilisateur_id INTEGER, groupe_id INTEGER, mail TEXT, animateur INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS i_inv ON invitation(reunion_id);
CREATE TABLE IF NOT EXISTS seance(id INTEGER PRIMARY KEY AUTOINCREMENT, reunion_id INTEGER NOT NULL, debut TEXT, fin TEXT, maxi INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS i_sea ON seance(reunion_id);
CREATE TABLE IF NOT EXISTS presence(id INTEGER PRIMARY KEY, seance_id INTEGER NOT NULL, utilisateur_id INTEGER, nom TEXT, invite INTEGER DEFAULT 0, arrivee TEXT, depart TEXT);
CREATE INDEX IF NOT EXISTS i_pre ON presence(seance_id);
CREATE TABLE IF NOT EXISTS message(id INTEGER PRIMARY KEY, reunion_id INTEGER NOT NULL, seance_id INTEGER, auteur_id INTEGER, nom TEXT, date TEXT, texte TEXT, fichier TEXT);
CREATE INDEX IF NOT EXISTS i_msg ON message(reunion_id);
CREATE TABLE IF NOT EXISTS sondage(id INTEGER PRIMARY KEY, reunion_id INTEGER NOT NULL, seance_id INTEGER, question TEXT, options TEXT, votes TEXT, votants INTEGER, date TEXT);
CREATE TABLE IF NOT EXISTS partage(id INTEGER PRIMARY KEY, jeton TEXT NOT NULL UNIQUE, reunion_id INTEGER NOT NULL, nom TEXT, taille INTEGER, date TEXT);
""")
