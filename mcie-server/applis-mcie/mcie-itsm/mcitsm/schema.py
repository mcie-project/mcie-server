# -*- coding: utf-8 -*-
"""MCIE ITSM : description des objets (tables, champs, droits).

Tout objet simple (matériel, contrat, fournisseur, utilisateur…) est décrit ici une seule fois :
la base SQLite, l'API et les écrans (listes, fiches, exports, imports CSV) en découlent.
Ajouter un champ = ajouter une ligne ; la colonne est créée au démarrage suivant.
"""

PROFILS = {
    "admin": "Administrateur",
    "superviseur": "Superviseur",
    "technicien": "Technicien",
    "observateur": "Observateur (lecture seule)",
    "demandeur": "Demandeur (libre-service)",
}
STAFF = ("admin", "superviseur", "technicien", "observateur")   # voient tout le support
AGIT = ("admin", "superviseur", "technicien")                    # traitent les tickets
CHEFS = ("admin", "superviseur")
TOUS = tuple(PROFILS)


def c(nom, lib, typ="text", **kw):
    d = {"nom": nom, "lib": lib, "type": typ}
    d.update(kw)
    return d


def ref(nom, lib, vers, **kw):
    return c(nom, lib, "ref", vers=vers, **kw)


def sel(nom, lib, options, **kw):
    return c(nom, lib, "select", options=[list(o) if isinstance(o, tuple) else [o, o] for o in options], **kw)


NOTE = c("commentaire", "Commentaire", "textarea", section="Commentaire")

COMMUN_ACTIF = [
    c("nom", "Nom", requis=1, liste=1),
    ref("statut_id", "Statut", "statut_actif", liste=1),
    ref("type_id", "Type", "type_actif", liste=1),
    ref("fabricant_id", "Fabricant", "fabricant", liste=1),
    c("modele", "Modèle", liste=1),
    c("serie", "Numéro de série", liste=1),
    c("inventaire", "Numéro d'inventaire", liste=1),
    ref("lieu_id", "Lieu", "lieu", liste=1, section="Affectation"),
    ref("utilisateur_id", "Utilisateur", "utilisateur", liste=1, section="Affectation"),
    ref("groupe_id", "Groupe utilisateur", "groupe", section="Affectation"),
    ref("technicien_id", "Technicien responsable", "utilisateur", section="Affectation"),
    c("reservable", "Réservable (prêt de matériel)", "bool", section="Affectation"),
]
RESEAU_ACTIF = [
    c("ip", "Adresse IP", liste=1, section="Réseau et système"),
    c("mac", "Adresse MAC", section="Réseau et système"),
]
SYSTEME_ACTIF = [
    c("os", "Système d'exploitation", liste=1, section="Réseau et système"),
    c("domaine", "Domaine / groupe de travail", section="Réseau et système"),
    c("processeur", "Processeur", section="Réseau et système"),
    c("ram_mo", "Mémoire (Mo)", "int", section="Réseau et système"),
    c("disque_go", "Disques (Go)", "int", section="Réseau et système"),
    c("uuid", "UUID", section="Réseau et système"),
]
ACHAT_ACTIF = [
    c("date_achat", "Date d'achat", "date", section="Achat et garantie"),
    c("garantie_mois", "Garantie (mois)", "int", section="Achat et garantie"),
    c("fin_garantie", "Fin de garantie", "date", section="Achat et garantie", aide="calculée si elle est vide"),
    c("valeur", "Valeur d'achat (€)", "money", section="Achat et garantie"),
    ref("fournisseur_id", "Fournisseur", "fournisseur", section="Achat et garantie"),
    ref("contrat_id", "Contrat", "contrat", section="Achat et garantie"),
    ref("budget_id", "Budget", "budget", section="Achat et garantie"),
    c("commande", "Numéro de commande / facture", section="Achat et garantie"),
]
AUTRES_ACTIF = [
    c("ports", "Nombre de ports", "int", section="Caractéristiques"),
    c("firmware", "Micrologiciel (firmware)", section="Caractéristiques"),
    c("taille", "Taille (pouces)", "money", section="Caractéristiques"),
    c("pages", "Compteur de pages", "int", section="Caractéristiques"),
    c("ligne", "Numéro de téléphone / ligne", section="Caractéristiques"),
    c("imei", "IMEI", section="Caractéristiques"),
    c("unites", "Hauteur (U)", "int", section="Caractéristiques"),
]
TOUS_CHAMPS_ACTIF = COMMUN_ACTIF + RESEAU_ACTIF + SYSTEME_ACTIF + AUTRES_ACTIF + ACHAT_ACTIF + [NOTE]

# genre -> (libellé, pluriel, groupes de champs, champs propres)
GENRES = {
    "ordinateur": ("Ordinateur", "Ordinateurs", True, True, []),
    "moniteur": ("Moniteur", "Moniteurs", False, False, ["taille"]),
    "reseau": ("Matériel réseau", "Matériels réseau", True, False, ["ports", "firmware"]),
    "peripherique": ("Périphérique", "Périphériques", False, False, []),
    "imprimante": ("Imprimante", "Imprimantes", True, False, ["pages", "firmware"]),
    "telephone": ("Téléphone", "Téléphones", True, False, ["ligne", "imei"]),
    "baie": ("Baie", "Baies", False, False, ["unites"]),
}

OBJETS = {}


def objet(cle, table, lib, libs, champs, lire=STAFF, ecrire=CHEFS, groupe="", tri="nom", titre="nom", **kw):
    OBJETS[cle] = dict(cle=cle, table=table, lib=lib, libs=libs, champs=champs, lire=lire, ecrire=ecrire,
                       groupe=groupe, tri=tri, titre=titre, **kw)


for _g, (_l, _ls, _res, _sys, _propres) in GENRES.items():
    objet(_g, "actif", _l, _ls,
          COMMUN_ACTIF + (RESEAU_ACTIF if _res else []) + (SYSTEME_ACTIF if _sys else [])
          + [x for x in AUTRES_ACTIF if x["nom"] in _propres] + ACHAT_ACTIF + [NOTE],
          ecrire=AGIT, groupe="Parc", genre=_g, corbeille=1, docs=1, journal=1)

objet("logiciel", "logiciel", "Logiciel", "Logiciels", [
    c("nom", "Nom", requis=1, liste=1), ref("fabricant_id", "Éditeur", "fabricant", liste=1),
    sel("categorie", "Catégorie", ["Bureautique", "Système", "Sécurité", "Développement", "Métier", "Réseau", "Multimédia", "Autre"], liste=1),
    c("interdit", "Logiciel interdit", "bool", liste=1, aide="signalé dans le tableau de bord s'il est installé"),
    NOTE], ecrire=AGIT, groupe="Parc", docs=1, journal=1)
objet("consommable", "consommable", "Consommable", "Cartouches et consommables", [
    c("nom", "Nom", requis=1, liste=1), c("reference", "Référence", liste=1),
    sel("type", "Type", ["Cartouche / toner", "Papier", "Câble", "Pile / batterie", "Pièce détachée", "Autre"], liste=1),
    c("stock", "Stock", "int", liste=1), c("seuil", "Seuil d'alerte", "int", liste=1),
    c("compatible", "Modèles compatibles"), ref("lieu_id", "Lieu de stockage", "lieu", liste=1),
    ref("fournisseur_id", "Fournisseur", "fournisseur"), c("prix", "Prix unitaire (€)", "money"), NOTE],
    ecrire=AGIT, groupe="Parc", docs=1, journal=1)

objet("licence", "licence", "Licence", "Licences", [
    c("nom", "Nom", requis=1, liste=1), ref("logiciel_id", "Logiciel", "logiciel", liste=1),
    sel("type", "Type", ["Par poste", "Par utilisateur", "Volume", "OEM", "Abonnement", "Libre"], liste=1),
    c("nombre", "Nombre acheté", "int", liste=1), c("cle_licence", "Clé / numéro", secret_lecture=1),
    c("achat", "Date d'achat", "date"), c("expiration", "Expiration", "date", liste=1),
    c("cout", "Coût (€)", "money", liste=1), ref("fournisseur_id", "Fournisseur", "fournisseur"),
    ref("budget_id", "Budget", "budget"), NOTE], groupe="Gestion", docs=1, journal=1)
objet("contrat", "contrat", "Contrat", "Contrats", [
    c("nom", "Nom", requis=1, liste=1), c("numero", "Numéro", liste=1),
    sel("type", "Type", ["Maintenance", "Garantie", "Location", "Abonnement", "Assurance", "Télécom / Internet", "Prestation", "Autre"], liste=1),
    ref("fournisseur_id", "Fournisseur", "fournisseur", liste=1), c("debut", "Début", "date", liste=1),
    c("fin", "Fin", "date", liste=1), c("preavis_mois", "Préavis (mois)", "int"),
    c("cout", "Coût (€)", "money", liste=1),
    sel("periodicite", "Périodicité", ["Mensuelle", "Trimestrielle", "Annuelle", "Unique"]),
    c("tacite", "Tacite reconduction", "bool"), ref("budget_id", "Budget", "budget"), NOTE], groupe="Gestion", docs=1, journal=1)
objet("fournisseur", "fournisseur", "Fournisseur", "Fournisseurs", [
    c("nom", "Nom", requis=1, liste=1), sel("type", "Type", ["Matériel", "Logiciel", "Prestataire", "Opérateur", "Autre"], liste=1),
    c("telephone", "Téléphone", liste=1), c("mail", "Adresse e-mail", "email", liste=1), c("site", "Site web"),
    c("adresse", "Adresse", "textarea"), c("numero_client", "Numéro client"), NOTE], groupe="Gestion", docs=1, journal=1)
objet("contact", "contact", "Contact", "Contacts", [
    c("nom", "Nom", requis=1, liste=1), c("prenom", "Prénom", liste=1), c("fonction", "Fonction", liste=1),
    ref("fournisseur_id", "Fournisseur", "fournisseur", liste=1), c("telephone", "Téléphone", liste=1),
    c("mobile", "Mobile"), c("mail", "Adresse e-mail", "email", liste=1), NOTE], groupe="Gestion", journal=1)
objet("budget", "budget", "Budget", "Budgets", [
    c("nom", "Nom", requis=1, liste=1), c("debut", "Début", "date", liste=1), c("fin", "Fin", "date", liste=1),
    c("montant", "Montant (€)", "money", liste=1), NOTE], groupe="Gestion", docs=1, journal=1)
objet("certificat", "certificat", "Certificat", "Certificats et domaines", [
    c("nom", "Nom", requis=1, liste=1), sel("type", "Type", ["Certificat TLS", "Nom de domaine", "Signature", "Autre"], liste=1),
    c("emetteur", "Émetteur / registraire", liste=1), c("debut", "Début", "date"), c("expiration", "Expiration", "date", liste=1),
    ref("technicien_id", "Responsable", "utilisateur", liste=1), NOTE], ecrire=AGIT, groupe="Gestion", docs=1, journal=1)

objet("projet", "projet", "Projet", "Projets", [
    c("nom", "Nom", requis=1, liste=1), c("code", "Code", liste=1),
    sel("etat", "État", [("nouveau", "Nouveau"), ("en_cours", "En cours"), ("attente", "En attente"), ("termine", "Terminé"), ("abandonne", "Abandonné")], liste=1, defaut="nouveau"),
    ref("chef_id", "Chef de projet", "utilisateur", liste=1), ref("groupe_id", "Équipe", "groupe"),
    c("debut", "Début prévu", "date", liste=1), c("fin", "Fin prévue", "date", liste=1),
    ref("budget_id", "Budget", "budget"), c("description", "Description", "textarea"), NOTE],
    ecrire=AGIT, groupe="Outils", docs=1, journal=1)
objet("projet_tache", "projet_tache", "Tâche de projet", "Tâches de projet", [
    c("nom", "Tâche", requis=1, liste=1), ref("projet_id", "Projet", "projet", requis=1, liste=1),
    sel("etat", "État", [("a_faire", "À faire"), ("en_cours", "En cours"), ("fait", "Terminée")], liste=1, defaut="a_faire"),
    ref("utilisateur_id", "Responsable", "utilisateur", liste=1), c("debut", "Début", "datetime", liste=1),
    c("fin", "Fin", "datetime", liste=1), c("avancement", "Avancement (%)", "int", liste=1), NOTE],
    ecrire=AGIT, groupe="", tri="debut")
objet("kb_article", "kb_article", "Article", "Base de connaissances", [
    c("nom", "Titre", requis=1, liste=1), ref("categorie_id", "Catégorie", "categorie", liste=1),
    c("faq", "Visible dans la FAQ du libre-service", "bool", liste=1),
    c("contenu", "Contenu", "textarea", grand=1, aide="**gras**, `code`, listes « - », titres « ## », liens https://…"),
    c("vues", "Consultations", "int", lecture=1, liste=1)], ecrire=AGIT, groupe="Outils", docs=1, journal=1)
objet("annonce", "annonce", "Annonce", "Annonces", [
    c("nom", "Titre", requis=1, liste=1), sel("niveau", "Niveau", [("info", "Information"), ("warn", "Perturbation"), ("ko", "Incident majeur")], liste=1, defaut="info"),
    c("contenu", "Texte", "textarea"), c("debut", "Affichée à partir du", "datetime", liste=1),
    c("fin", "Jusqu'au", "datetime", liste=1), c("public", "Visible par les demandeurs", "bool", liste=1, defaut=1)],
    ecrire=AGIT, groupe="Outils", tri="debut")
objet("reservation", "reservation", "Réservation", "Réservations", [
    ref("actif_id", "Matériel", "actif", requis=1, liste=1, filtre="reservable"), ref("utilisateur_id", "Réservé par", "utilisateur", liste=1),
    c("debut", "Du", "datetime", requis=1, liste=1), c("fin", "Au", "datetime", requis=1, liste=1),
    c("commentaire", "Motif", liste=1)], lire=TOUS, ecrire=TOUS, groupe="Outils", tri="debut", titre="debut")

objet("utilisateur", "utilisateur", "Utilisateur", "Utilisateurs", [
    c("login", "Identifiant", requis=1, liste=1), c("nom", "Nom", liste=1), c("prenom", "Prénom", liste=1),
    c("mail", "Adresse e-mail", "email", liste=1),
    sel("profil", "Profil", list(PROFILS.items()), requis=1, liste=1, defaut="demandeur"),
    c("actif", "Compte actif", "bool", liste=1, defaut=1), c("telephone", "Téléphone"), c("fonction", "Fonction"),
    ref("lieu_id", "Lieu", "lieu", liste=1),
    c("source", "Origine du compte", lecture=1, liste=1), c("derniere_connexion", "Dernière connexion", "datetime", lecture=1, liste=1),
    c("mdp", "Nouveau mot de passe", "password", aide="12 caractères minimum ; laisser vide pour ne pas le changer"),
    c("doit_changer", "Doit changer son mot de passe à la prochaine connexion", "bool"), NOTE],
    ecrire=("admin",), groupe="Administration", titre="login", tri="nom", journal=1)
objet("groupe", "groupe", "Groupe", "Groupes", [
    c("nom", "Nom", requis=1, liste=1), c("assignable", "Peut recevoir des tickets", "bool", liste=1, defaut=1),
    ref("responsable_id", "Responsable", "utilisateur", liste=1), c("mail", "Adresse e-mail du groupe", "email"), NOTE],
    ecrire=("admin",), groupe="Administration", journal=1)
objet("lieu", "lieu", "Lieu", "Lieux", [
    c("nom", "Nom", requis=1, liste=1), ref("parent_id", "Lieu parent", "lieu", liste=1), c("batiment", "Bâtiment", liste=1),
    c("salle", "Salle", liste=1), c("adresse", "Adresse", "textarea"), NOTE], ecrire=CHEFS, groupe="Administration")

URG = [("5", "Très haute"), ("4", "Haute"), ("3", "Moyenne"), ("2", "Basse"), ("1", "Très basse")]
TYPE_T = [("incident", "Incident"), ("demande", "Demande")]
objet("categorie", "categorie", "Catégorie", "Catégories", [
    c("nom", "Nom", requis=1, liste=1), ref("parent_id", "Catégorie parente", "categorie", liste=1),
    ref("groupe_id", "Groupe attribué d'office", "groupe", liste=1), ref("technicien_id", "Technicien attribué d'office", "utilisateur", liste=1),
    c("visible", "Proposée aux demandeurs", "bool", liste=1, defaut=1), NOTE], lire=TOUS, ecrire=CHEFS, groupe="Configuration")
objet("sla", "sla", "Niveau de service", "Niveaux de service (SLA)", [
    c("nom", "Nom", requis=1, liste=1), sel("priorite", "Appliqué à la priorité", [("6", "Majeure")] + URG, requis=1, liste=1),
    c("tto", "Prise en charge (minutes ouvrées)", "int", liste=1), c("ttr", "Résolution (minutes ouvrées)", "int", liste=1),
    c("actif", "Actif", "bool", liste=1, defaut=1)], ecrire=CHEFS, groupe="Configuration", tri="priorite")
objet("regle", "regle", "Règle métier", "Règles métier", [
    c("nom", "Nom", requis=1, liste=1), c("ordre", "Ordre", "int", liste=1, defaut=10), c("actif", "Active", "bool", liste=1, defaut=1),
    sel("champ", "Si", [("titre", "Titre"), ("contenu", "Description"), ("demandeur", "Demandeur (identifiant ou e-mail)"), ("source", "Origine"), ("type", "Type"), ("categorie", "Catégorie (nom)")], requis=1, liste=1),
    sel("test", "Condition", [("contient", "contient"), ("egal", "est égal à"), ("commence", "commence par"), ("regex", "correspond à l'expression")], requis=1, liste=1),
    c("valeur", "Valeur", requis=1, liste=1),
    ref("groupe_id", "Alors attribuer au groupe", "groupe", liste=1), ref("technicien_id", "Alors attribuer au technicien", "utilisateur", liste=1),
    ref("categorie_id", "Alors classer dans", "categorie", liste=1),
    sel("urgence", "Alors fixer l'urgence", URG), sel("impact", "Alors fixer l'impact", URG)],
    ecrire=CHEFS, groupe="Configuration", tri="ordre")
objet("gabarit", "gabarit", "Gabarit", "Gabarits de réponse", [
    c("nom", "Nom", requis=1, liste=1), sel("nature", "Utilisé pour", [("suivi", "Suivi"), ("tache", "Tâche"), ("solution", "Solution")], liste=1, defaut="suivi"),
    c("contenu", "Texte", "textarea", grand=1, requis=1)], ecrire=AGIT, groupe="Configuration")
objet("catalogue", "catalogue", "Formulaire", "Catalogue de services", [
    c("nom", "Nom du service", requis=1, liste=1), c("description", "Description courte", liste=1),
    c("rubrique", "Rubrique", liste=1), sel("type", "Crée un ticket de type", TYPE_T, liste=1, defaut="demande"),
    ref("categorie_id", "Catégorie", "categorie", liste=1), c("ordre", "Ordre", "int", defaut=10),
    c("actif", "Actif", "bool", liste=1, defaut=1), c("validation", "Accord du superviseur nécessaire", "bool"),
    c("questions", "Questions", "textarea", grand=1,
      aide="une par ligne : Libellé | texte, zone, nombre, date, liste ou case | obligatoire (oui/non) | choix 1 ; choix 2")],
    lire=TOUS, ecrire=CHEFS, groupe="Configuration", tri="ordre")
objet("recurrent", "recurrent", "Ticket récurrent", "Tickets récurrents", [
    c("nom", "Titre du ticket", requis=1, liste=1), c("actif", "Actif", "bool", liste=1, defaut=1),
    sel("periode", "Périodicité", [("jour", "Tous les jours"), ("semaine", "Toutes les semaines"), ("mois", "Tous les mois"), ("trimestre", "Tous les trimestres"), ("an", "Tous les ans")], requis=1, liste=1),
    c("prochaine", "Prochaine création", "datetime", requis=1, liste=1), sel("type", "Type", TYPE_T, defaut="demande"),
    ref("categorie_id", "Catégorie", "categorie", liste=1), ref("groupe_id", "Groupe attribué", "groupe"),
    ref("technicien_id", "Technicien attribué", "utilisateur"), ref("demandeur_id", "Demandeur", "utilisateur"),
    sel("urgence", "Urgence", URG, defaut="3"), c("contenu", "Description", "textarea", grand=1)],
    ecrire=CHEFS, groupe="Assistance", tri="prochaine")
for _k, _l, _ls in (("statut_actif", "Statut de matériel", "Statuts de matériel"), ("type_actif", "Type de matériel", "Types de matériel"),
                    ("fabricant", "Fabricant", "Fabricants")):
    objet(_k, _k, _l, _ls, [c("nom", "Nom", requis=1, liste=1), c("commentaire", "Commentaire", liste=1)], ecrire=AGIT, groupe="Configuration")

# cible générique des références vers n'importe quel matériel
objet("actif", "actif", "Matériel", "Matériels", TOUS_CHAMPS_ACTIF, lire=STAFF, ecrire=AGIT, groupe="", corbeille=1, docs=1, journal=1)

# ------------------------------------------------------------------ assistance (ITIL)
ITIL = {
    "ticket": dict(lib="Ticket", libs="Tickets", statuts=[
        ("nouveau", "Nouveau"), ("attribue", "En cours (attribué)"), ("planifie", "En cours (planifié)"),
        ("attente", "En attente"), ("resolu", "Résolu"), ("clos", "Clos")]),
    "probleme": dict(lib="Problème", libs="Problèmes", statuts=[
        ("nouveau", "Nouveau"), ("attribue", "En cours (attribué)"), ("planifie", "En cours (planifié)"), ("attente", "En attente"),
        ("observation", "En observation"), ("resolu", "Résolu"), ("clos", "Clos")]),
    "changement": dict(lib="Changement", libs="Changements", statuts=[
        ("nouveau", "Nouveau"), ("evaluation", "Évaluation"), ("approbation", "Approbation"), ("attribue", "Accepté"),
        ("planifie", "Planifié"), ("attente", "En attente"), ("test", "Test"), ("resolu", "Appliqué"), ("clos", "Clos"), ("refuse", "Refusé")]),
}
TERMINES = ("resolu", "clos", "refuse")
PRIORITES = {6: "Majeure", 5: "Très haute", 4: "Haute", 3: "Moyenne", 2: "Basse", 1: "Très basse"}
SOURCES = {"portail": "Portail web", "courriel": "Courriel", "telephone": "Téléphone", "direct": "En direct", "catalogue": "Catalogue de services",
           "recurrent": "Ticket récurrent", "api": "API / supervision"}

SQL = """
CREATE TABLE IF NOT EXISTS param(cle TEXT PRIMARY KEY, valeur TEXT);
CREATE TABLE IF NOT EXISTS session(jeton TEXT PRIMARY KEY, utilisateur_id INTEGER NOT NULL, csrf TEXT, cree REAL, vu REAL, ip TEXT, agent TEXT);
CREATE TABLE IF NOT EXISTS jeton_api(id INTEGER PRIMARY KEY, nom TEXT, empreinte TEXT UNIQUE, utilisateur_id INTEGER, cree TEXT, vu TEXT);
CREATE TABLE IF NOT EXISTS membre(groupe_id INTEGER, utilisateur_id INTEGER, PRIMARY KEY(groupe_id, utilisateur_id));
CREATE TABLE IF NOT EXISTS itil(
  id INTEGER PRIMARY KEY AUTOINCREMENT, genre TEXT NOT NULL, titre TEXT NOT NULL, contenu TEXT, type TEXT, statut TEXT NOT NULL,
  urgence INTEGER, impact INTEGER, priorite INTEGER, categorie_id INTEGER, lieu_id INTEGER, source TEXT, cree_par INTEGER,
  ouvert TEXT, modifie TEXT, pris TEXT, resolu TEXT, clos TEXT, sla_id INTEGER, tto TEXT, ttr TEXT, attente_depuis TEXT,
  note INTEGER, note_texte TEXT, supprime INTEGER DEFAULT 0,
  causes TEXT, symptomes TEXT, impacts TEXT, deploiement TEXT, retour_arriere TEXT, controle TEXT, prevu_debut TEXT, prevu_fin TEXT,
  catalogue_id INTEGER, alerte INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS i_itil ON itil(genre, supprime, statut);
CREATE TABLE IF NOT EXISTS itil_acteur(id INTEGER PRIMARY KEY, itil_id INTEGER NOT NULL, role TEXT NOT NULL, utilisateur_id INTEGER, groupe_id INTEGER);
CREATE INDEX IF NOT EXISTS i_acteur ON itil_acteur(itil_id, role);
CREATE INDEX IF NOT EXISTS i_acteur_u ON itil_acteur(utilisateur_id);
CREATE TABLE IF NOT EXISTS itil_evt(id INTEGER PRIMARY KEY, itil_id INTEGER NOT NULL, nature TEXT NOT NULL, auteur_id INTEGER, date TEXT, contenu TEXT,
  prive INTEGER DEFAULT 0, duree INTEGER DEFAULT 0, etat TEXT, cible_id INTEGER, debut TEXT, fin TEXT, reponse TEXT);
CREATE INDEX IF NOT EXISTS i_evt ON itil_evt(itil_id);
CREATE TABLE IF NOT EXISTS itil_actif(itil_id INTEGER, actif_id INTEGER, PRIMARY KEY(itil_id, actif_id));
CREATE TABLE IF NOT EXISTS itil_lien(a INTEGER, b INTEGER, PRIMARY KEY(a, b));
CREATE TABLE IF NOT EXISTS document(id INTEGER PRIMARY KEY, objet TEXT, objet_id INTEGER, nom TEXT, fichier TEXT, taille INTEGER, mime TEXT, auteur_id INTEGER, date TEXT, prive INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS i_doc ON document(objet, objet_id);
CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY, date TEXT, utilisateur_id INTEGER, auteur TEXT, objet TEXT, objet_id INTEGER, action TEXT, detail TEXT, ip TEXT);
CREATE INDEX IF NOT EXISTS i_journal ON journal(objet, objet_id);
CREATE TABLE IF NOT EXISTS relation(id INTEGER PRIMARY KEY, a INTEGER, b INTEGER, type TEXT, UNIQUE(a, b, type));
CREATE TABLE IF NOT EXISTS installation(id INTEGER PRIMARY KEY, logiciel_id INTEGER, actif_id INTEGER, version TEXT, date TEXT, auto INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS i_inst_a ON installation(actif_id);
CREATE INDEX IF NOT EXISTS i_inst_l ON installation(logiciel_id);
CREATE TABLE IF NOT EXISTS agent(id INTEGER PRIMARY KEY, deviceid TEXT UNIQUE, agentid TEXT, version TEXT, etiquette TEXT, actif_id INTEGER, contact TEXT, inventaire TEXT, ip TEXT);
CREATE TABLE IF NOT EXISTS courriel(id INTEGER PRIMARY KEY, date TEXT, a TEXT, sujet TEXT, corps TEXT, itil_id INTEGER, etat TEXT DEFAULT 'attente', essais INTEGER DEFAULT 0, prochain REAL DEFAULT 0, erreur TEXT);
CREATE TABLE IF NOT EXISTS notif(id INTEGER PRIMARY KEY, utilisateur_id INTEGER, date TEXT, texte TEXT, itil_id INTEGER, lu INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS i_notif ON notif(utilisateur_id, lu);
"""

SQL_TYPES = {"int": "INTEGER", "bool": "INTEGER", "ref": "INTEGER", "money": "REAL"}
COLONNES_PLUS = {   # colonnes techniques en plus des champs décrits
    "actif": ["genre TEXT", "supprime INTEGER DEFAULT 0", "inventaire_auto TEXT", "inventaire_date TEXT"],
    "utilisateur": ["mdp_hash TEXT", "totp TEXT", "totp_actif INTEGER DEFAULT 0", "dn TEXT", "prefs TEXT"],
}

DEFAUTS_LISTES = {
    "statut_actif": ["En service", "En stock", "En réparation", "Prêté", "Hors service", "Au rebut"],
    "type_actif": ["Portable", "Bureau", "Serveur", "Machine virtuelle", "Station de travail", "Commutateur", "Routeur", "Pare-feu", "Point d'accès Wi-Fi", "NAS",
                   "Laser", "Jet d'encre", "Multifonction", "Smartphone", "Téléphone IP", "Tablette", "Écran LCD", "Vidéoprojecteur", "Clavier / souris", "Station d'accueil", "Onduleur"],
    "categorie": ["Matériel", "Logiciel", "Réseau et Internet", "Messagerie", "Comptes et accès", "Impression", "Téléphonie", "Sécurité", "Serveurs et sauvegardes", "Autre"],
}
DEFAUT_SLA = [("Majeure", 6, 15, 120), ("Très haute", 5, 30, 240), ("Haute", 4, 60, 480), ("Moyenne", 3, 240, 1440), ("Basse", 2, 480, 2400), ("Très basse", 1, 960, 4800)]
DEFAUT_CATALOGUE = [
    ("Signaler une panne", "Un appareil ou un logiciel ne fonctionne plus", "Dépannage", "incident", "Matériel", 0,
     "Que se passe-t-il ? | zone | oui\nDepuis quand ? | texte | non\nÊtes-vous bloqué dans votre travail ? | liste | oui | Oui ; Partiellement ; Non"),
    ("Mot de passe oublié ou compte bloqué", "Retrouver l'accès à votre session ou à une application", "Comptes et accès", "incident", "Comptes et accès", 0,
     "Application ou service concerné | liste | oui | Session de l'ordinateur ; Messagerie ; Wi-Fi ; Autre\nMessage affiché | texte | non"),
    ("Demander un logiciel", "Installation d'un logiciel sur votre poste", "Logiciels", "demande", "Logiciel", 1,
     "Nom du logiciel | texte | oui\nNom de l'ordinateur | texte | non\nPourquoi en avez-vous besoin ? | zone | oui"),
    ("Demander du matériel", "Écran, clavier, ordinateur, casque…", "Matériel", "demande", "Matériel", 1,
     "Matériel souhaité | liste | oui | Ordinateur portable ; Écran ; Clavier / souris ; Casque ; Station d'accueil ; Autre\nDate souhaitée | date | non\nMotif | zone | oui"),
    ("Arrivée d'un collaborateur", "Compte, poste, messagerie et accès", "Comptes et accès", "demande", "Comptes et accès", 1,
     "Nom et prénom | texte | oui\nDate d'arrivée | date | oui\nService | texte | oui\nAccès à la messagerie | case | non\nOrdinateur portable | case | non"),
]
PARAMS = {
    "organisation": "Martins & Cie", "url": "", "accueil": "Bienvenue sur le portail d'assistance informatique.",
    "cloture_auto_jours": 5, "reouverture": 1, "satisfaction": 1, "ticket_impact_defaut": 3,
    "heure_debut": "08:30", "heure_fin": "18:00", "jours_ouvres": "1,2,3,4,5", "feries_fr": 1, "feries": "",
    "alerte_sla_pct": 80, "alerte_jours": 60, "session_heures": 12, "taille_max_mo": 20,
    "sauvegarde_auto": 1, "sauvegarde_garder": 14,
    "smtp_actif": 0, "smtp_hote": "", "smtp_port": 587, "smtp_securite": "starttls", "smtp_user": "", "smtp_mdp": "", "smtp_de": "", "smtp_verifier": 1,
    "imap_actif": 0, "imap_hote": "", "imap_port": 993, "imap_user": "", "imap_mdp": "", "imap_dossier": "INBOX", "imap_inconnus": 0, "imap_verifier": 1,
    "ldap_actif": 0, "ldap_modele": "synology", "ldap_uri": "", "ldap_base": "", "ldap_dn": "", "ldap_mdp": "", "ldap_filtre": "(objectClass=person)",
    "ldap_login": "uid", "ldap_nom": "sn", "ldap_prenom": "givenName", "ldap_mail": "mail", "ldap_profil": "demandeur", "ldap_verifier": 1, "ldap_starttls": 0,
    "inventaire_actif": 1, "inventaire_heures": 24, "inventaire_reseaux": "127.0.0.0/8, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, ::1/128, fc00::/7",
    "inventaire_user": "", "inventaire_mdp": "", "inventaire_logiciels": 1,
}
SECRETS = ("smtp_mdp", "imap_mdp", "ldap_mdp", "inventaire_mdp")
