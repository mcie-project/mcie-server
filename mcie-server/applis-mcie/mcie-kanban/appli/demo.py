# -*- coding: utf-8 -*-
"""MCIE Kanban : données d'exemple (organisation fictive)."""
import datetime as dt
import random
import secrets

from mcsocle import objets
from mcsocle.core import Erreur, ecrire_date, executer, hacher, modifier, tx, un, val

from . import api


def remplir():
    if val("SELECT count(*) FROM projet"):
        raise Erreur("La base contient déjà des projets : les exemples ne sont ajoutés que dans une base vide.")
    adm = un("SELECT * FROM utilisateur WHERE profil='admin' ORDER BY id")
    h, auj = random.Random(5), dt.date.today()
    j = lambda n: (auj + dt.timedelta(n)).isoformat()
    with tx():
        g = {}
        for lo, pr, no, prof in (("c.moreau", "Claire", "Moreau", "chef"), ("k.diallo", "Karim", "Diallo", "utilisateur"), ("l.petit", "Laura", "Petit", "utilisateur"), ("t.marchand", "Théo", "Marchand", "utilisateur")):
            i = objets.enregistrer(adm, "utilisateur", dict(login=lo, prenom=pr, nom=no, profil=prof, actif=1, mail=lo + "@martinscie.example"))
            modifier("utilisateur", i, dict(mdp_hash=hacher(secrets.token_urlsafe(20))))
            g[lo] = un("SELECT * FROM utilisateur WHERE id=?", i)
        cm = g["c.moreau"]
        p = api.projet_creer(None, cm, {}, dict(nom="Migration vers Debian 13", description="Mise à niveau des serveurs Linux du siège.", couleur="cyan", debut=j(-20), fin=j(40)))["id"]
        for lo, r in (("k.diallo", "membre"), ("l.petit", "gerant"), ("t.marchand", "lecteur")):
            api.projet_partie(None, cm, {}, dict(utilisateur_id=g[lo]["id"], role=r), p, "membre")
        api.projet_partie(None, cm, {}, dict(utilisateur_id=adm["id"], role="membre"), p, "membre")
        api.projet_partie(None, cm, {}, dict(nom="Urgences"), p, "couloir")
        cats = {n: api.projet_partie(None, cm, {}, dict(nom=n, couleur=c), p, "categorie")["id"] for n, c in (("Serveurs", "bleu"), ("Réseau", "violet"), ("Documentation", "vert"))}
        cols = {c["nom"]: c["id"] for c in api._structure(dict(id=p))["colonnes"]}
        api.projet_partie(None, cm, {}, dict(id=cols["En cours"], nom="En cours", limite=4), p, "colonne")
        api.projet_partie(None, cm, {}, dict(evenement="colonne", colonne_id=cols["En cours"], action="moi"), p, "automate")
        cou = [c["id"] for c in api._structure(dict(id=p))["couloirs"]]
        liste = [("Lister les serveurs et leurs rôles", "Terminé", "l.petit", "Serveurs", "vert", -15, 1, ["inventaire"]), ("Vérifier la compatibilité des applications", "Terminé", "k.diallo", "Serveurs", "bleu", -9, 1, []), ("Sauvegarde complète avant migration", "À vérifier", "l.petit", "Serveurs", "orange", -1, 3, ["sauvegarde"]),
                 ("Migrer le serveur de fichiers", "En cours", "l.petit", "Serveurs", "bleu", 3, 2, ["nas"]), ("Mettre à jour les règles du pare-feu", "En cours", "k.diallo", "Réseau", "violet", 1, 2, ["pare-feu"]), ("Rédiger la procédure de retour arrière", "Prêt", "k.diallo", "Documentation", "vert", 6, 1, ["procédure"]),
                 ("Tester la restauration", "Prêt", None, "Serveurs", "jaune", 8, 1, ["sauvegarde"]), ("Migrer l'annuaire LDAP", "Prêt", "l.petit", "Serveurs", "rouge", 12, 3, ["ldap"]), ("Former l'équipe aux nouveautés", "Idées", None, "Documentation", "rose", 25, 0, []), ("Automatiser l'installation avec Ansible", "Idées", None, "Serveurs", "gris", None, 0, ["automatisation"])]
        ids = []
        for n, (ti, co, re_, ca, cl, ec, pr, et) in enumerate(liste):
            t = api.creer_tache(cm, api.projet(cm, p), dict(titre=ti, colonne_id=cols["Idées"], couloir_id=cou[1] if ti.startswith("Mettre à jour") else cou[0], responsable_id=g[re_]["id"] if re_ else None, categorie_id=cats[ca], couleur=cl, priorite=pr, etiquettes=et,
                                                            debut=j(ec - 6) if ec is not None else None, echeance=j(ec) if ec is not None else None, estime=h.choice([2, 4, 6, 8]), description="À préparer avec l'équipe.\n\n- Vérifier les prérequis\n- Prévenir les utilisateurs"))
            ids.append(t)
            d = dt.datetime.now() - dt.timedelta(20 - n)
            modifier("tache", t, dict(cree=ecrire_date(d)))
            executer("UPDATE mouvement SET date=? WHERE tache_id=?", ecrire_date(d), t)
            ordre = list(cols)
            for k in range(1, ordre.index(co) + 1):
                api.deplacer(g[re_] if re_ else cm, un("SELECT * FROM tache WHERE id=?", t), cols[ordre[k]], cou[1] if ti.startswith("Mettre à jour") else cou[0], None)
                d = min(d + dt.timedelta(h.randint(1, 4)), dt.datetime.now() - dt.timedelta(hours=1))
                executer("UPDATE mouvement SET date=? WHERE tache_id=? AND colonne_id=?", ecrire_date(d), t, cols[ordre[k]])
            if co == "Terminé":
                api.etat(g[re_], un("SELECT * FROM tache WHERE id=?", t), False)
                modifier("tache", t, dict(clos=ecrire_date(d + dt.timedelta(hours=5)), passe=h.choice([3, 5])))
        t = str(ids[3])
        for s, e in (("Copier les données", 2), ("Vérifier les droits", 1), ("Basculer les lecteurs réseau", 0)):
            api.tache_action(None, g["l.petit"], {}, dict(titre=s, responsable_id=g["l.petit"]["id"], estime=2), t, "sous")
            if e:
                api.tache_action(None, g["l.petit"], {}, dict(id=val("SELECT max(id) FROM sous_tache"), etat=e), t, "sous")
        api.tache_action(None, g["k.diallo"], {}, dict(texte="Les droits sont exportés dans le document partagé. @l.petit peux-tu relire ?"), t, "commentaire")
        api.tache_action(None, g["l.petit"], {}, dict(texte="C'est vérifié, on peut lancer la copie **ce soir**."), t, "commentaire")
        api.tache_action(None, g["l.petit"], {}, dict(tache=ids[2], type="lie"), t, "lien")
        p2 = api.projet_creer(None, cm, {}, dict(nom="Portes ouvertes", description="Organisation de la journée.", couleur="orange", modele="simple"))["id"]
        api.projet_partie(None, cm, {}, dict(utilisateur_id=adm["id"], role="membre"), p2, "membre")
        for ti, ec in (("Réserver la salle", 10), ("Imprimer les affiches", 15), ("Préparer la démonstration réseau", 20)):
            api.creer_tache(cm, api.projet(cm, p2), dict(titre=ti, echeance=j(ec), responsable_id=adm["id"] if "réseau" in ti else None))
        executer("DELETE FROM notif")
        executer("DELETE FROM courriel")
