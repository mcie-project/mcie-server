# -*- coding: utf-8 -*-
"""MCIE Kanban : tables et comptes."""
from mcsocle import registre as S

S.PROFILS.clear()
S.PROFILS.update({"admin": "Administrateur", "chef": "Créateur de projets", "utilisateur": "Utilisateur"})
S.PROFIL_DEFAUT = "utilisateur"
S.EQUIPE = ("admin", "chef", "utilisateur")
S.PARAMS.update({"accueil": "Bienvenue dans vos projets.", "tous_creent": 0, "rappel_jours": 1, "taille_max_mo": 50, "ldap_profil": "utilisateur"})
S.comptes()
S.USAGES += [("utilisateur", "projet", "proprietaire_id", "Projets"), ("utilisateur", "tache", "responsable_id", "Tâches"), ("utilisateur", "tache", "createur_id", "Tâches créées"), ("utilisateur", "commentaire", "auteur_id", "Commentaires")]
S.CASCADE["utilisateur"] += ["DELETE FROM projet_membre WHERE utilisateur_id=?1", "UPDATE sous_tache SET responsable_id=NULL WHERE responsable_id=?1", "UPDATE activite SET auteur_id=NULL WHERE auteur_id=?1"]
S.CASCADE["groupe"] += ["DELETE FROM projet_membre WHERE groupe_id=?1"]

S.SQL.append("""
CREATE TABLE IF NOT EXISTS projet(id INTEGER PRIMARY KEY AUTOINCREMENT, nom TEXT NOT NULL, description TEXT, couleur TEXT, debut TEXT, fin TEXT, proprietaire_id INTEGER, archive INTEGER DEFAULT 0, jeton TEXT UNIQUE, cree TEXT, modifie TEXT);
CREATE TABLE IF NOT EXISTS projet_membre(id INTEGER PRIMARY KEY, projet_id INTEGER NOT NULL, utilisateur_id INTEGER, groupe_id INTEGER, role TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS i_pm ON projet_membre(projet_id);
CREATE TABLE IF NOT EXISTS colonne(id INTEGER PRIMARY KEY AUTOINCREMENT, projet_id INTEGER NOT NULL, nom TEXT, position INTEGER, limite INTEGER DEFAULT 0, description TEXT);
CREATE TABLE IF NOT EXISTS couloir(id INTEGER PRIMARY KEY AUTOINCREMENT, projet_id INTEGER NOT NULL, nom TEXT, position INTEGER);
CREATE TABLE IF NOT EXISTS categorie(id INTEGER PRIMARY KEY AUTOINCREMENT, projet_id INTEGER NOT NULL, nom TEXT, couleur TEXT);
CREATE TABLE IF NOT EXISTS tache(id INTEGER PRIMARY KEY AUTOINCREMENT, projet_id INTEGER NOT NULL, colonne_id INTEGER, couloir_id INTEGER, position REAL, titre TEXT NOT NULL, description TEXT, couleur TEXT DEFAULT 'bleu',
  categorie_id INTEGER, responsable_id INTEGER, createur_id INTEGER, priorite INTEGER DEFAULT 1, debut TEXT, echeance TEXT, estime REAL, passe REAL DEFAULT 0, reference TEXT, repetition TEXT, ouverte INTEGER DEFAULT 1,
  cree TEXT, modifie TEXT, deplace TEXT, clos TEXT, rappel TEXT);
CREATE INDEX IF NOT EXISTS i_tache ON tache(projet_id, ouverte);
CREATE TABLE IF NOT EXISTS etiquette(tache_id INTEGER, nom TEXT, PRIMARY KEY(tache_id, nom));
CREATE TABLE IF NOT EXISTS sous_tache(id INTEGER PRIMARY KEY, tache_id INTEGER NOT NULL, titre TEXT, etat INTEGER DEFAULT 0, responsable_id INTEGER, estime REAL, passe REAL DEFAULT 0, position INTEGER, chrono REAL, chrono_par INTEGER);
CREATE INDEX IF NOT EXISTS i_st ON sous_tache(tache_id);
CREATE TABLE IF NOT EXISTS commentaire(id INTEGER PRIMARY KEY, tache_id INTEGER NOT NULL, auteur_id INTEGER, date TEXT, texte TEXT);
CREATE INDEX IF NOT EXISTS i_com ON commentaire(tache_id);
CREATE TABLE IF NOT EXISTS lien(id INTEGER PRIMARY KEY, a INTEGER, b INTEGER, type TEXT, UNIQUE(a, b, type));
CREATE TABLE IF NOT EXISTS lien_web(id INTEGER PRIMARY KEY, tache_id INTEGER, titre TEXT, url TEXT);
CREATE TABLE IF NOT EXISTS mouvement(id INTEGER PRIMARY KEY, tache_id INTEGER, projet_id INTEGER, colonne_id INTEGER, date TEXT);
CREATE INDEX IF NOT EXISTS i_mvt ON mouvement(projet_id, date);
CREATE TABLE IF NOT EXISTS activite(id INTEGER PRIMARY KEY, projet_id INTEGER, tache_id INTEGER, auteur_id INTEGER, date TEXT, texte TEXT);
CREATE INDEX IF NOT EXISTS i_act ON activite(projet_id, id);
CREATE TABLE IF NOT EXISTS automate(id INTEGER PRIMARY KEY, projet_id INTEGER, evenement TEXT, colonne_id INTEGER, action TEXT, valeur TEXT);
""")
COULEURS = {"bleu": "#3987e5", "cyan": "#12a5c4", "vert": "#2fa36b", "jaune": "#d0a215", "orange": "#dd7a2b", "rouge": "#d9485f", "violet": "#8a6de0", "rose": "#cf5fa6", "gris": "#6c7f9e"}
MODELES = {"simple": ["À faire", "En cours", "Terminé"], "complet": ["Idées", "Prêt", "En cours", "À vérifier", "Terminé"], "support": ["Nouveau", "Analyse", "Traitement", "Attente client", "Terminé"]}
