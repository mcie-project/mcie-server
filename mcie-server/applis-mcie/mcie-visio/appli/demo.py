# -*- coding: utf-8 -*-
"""MCIE Visio : données d'exemple (personnes et réunions fictives)."""
import datetime as dt
import json
import secrets

from mcsocle import objets
from mcsocle.core import Erreur, ecrire_date, hacher, inserer, modifier, tx, un, val

from . import api


def remplir():
    if val("SELECT count(*) FROM reunion"):
        raise Erreur("La base contient déjà des réunions : les exemples ne sont ajoutés que dans une base vide.")
    adm = un("SELECT * FROM utilisateur WHERE profil='admin' ORDER BY id")
    j = dt.datetime.now().replace(minute=0, second=0, microsecond=0)
    U = {"admin": adm["id"]}
    with tx():
        for lo, p, n, pr in (("l.petit", "Laura", "Petit", "organisateur"), ("k.diallo", "Karim", "Diallo", "organisateur"), ("s.nguyen", "Sophie", "Nguyen", "organisateur"), ("c.moreau", "Claire", "Moreau", "participant")):
            U[lo] = objets.enregistrer(adm, "utilisateur", dict(login=lo, prenom=p, nom=n, profil=pr, actif=1, mail=lo + "@martinscie.example"))
            modifier("utilisateur", U[lo], dict(mdp_hash=hacher(secrets.token_urlsafe(20))))
        g = objets.enregistrer(adm, "groupe", dict(nom="Équipe informatique"))
        for lo in ("l.petit", "k.diallo", "s.nguyen"):
            inserer("membre", dict(groupe_id=g, utilisateur_id=U[lo]))
        cree = lambda **k: api.enregistrer(adm, dict(k, prevenir=False))["id"]
        cree(nom="Point d'équipe", type="planifiee", debut=ecrire_date(j + dt.timedelta(hours=2)), duree=45, description="Avancement de la semaine et incidents en cours.", invitations=[dict(groupe_id=g)])
        cree(nom="Présentation du plan de sauvegarde", type="planifiee", debut=ecrire_date(j + dt.timedelta(days=1, hours=1)), duree=60, attente="invites", mdp="sauvegarde", invitations=[dict(utilisateur_id=U["l.petit"], animateur=1), dict(mail="client@exemple.fr")])
        cree(nom="Oral blanc : épreuve E5", type="planifiee", debut=ecrire_date(j + dt.timedelta(days=3)), duree=90, invitations=[dict(utilisateur_id=U["c.moreau"])])
        cree(nom="Salle Informatique", type="permanente", description="Toujours ouverte pour l'équipe.", invitations=[dict(groupe_id=g, animateur=1)])
        cree(nom="Salle des formateurs", type="permanente")
        r = cree(nom="Lancement du projet pare-feu", type="immediate", invitations=[dict(groupe_id=g)])
        a = j - dt.timedelta(days=4)
        modifier("reunion", r, dict(cree=ecrire_date(a), notes="## Décisions\n- Bascule du pare-feu **samedi à 8 h**\n- Karim prépare la configuration, Sophie la recette\n\n## À faire\n- Prévenir les utilisateurs mercredi",
                                    tableau=json.dumps([dict(id="a", par="x", o="rect", c="#00d4ff", w=4, p=[200, 300, 480, 440], x=""), dict(id="b", par="x", o="texte", c="#ffffff", w=6, p=[270, 385], x="Internet"), dict(id="c", par="x", o="rect", c="#ff5c7a", w=4, p=[660, 300, 940, 440], x=""), dict(id="d", par="x", o="texte", c="#ffffff", w=6, p=[745, 385], x="RFW01"), dict(id="e", par="x", o="fleche", c="#ffc35a", w=4, p=[485, 370, 652, 370], x="")])))
        s = inserer("seance", dict(reunion_id=r, debut=ecrire_date(a), fin=ecrire_date(a + dt.timedelta(minutes=38)), maxi=4))
        for nom, uid, x, y in (("Administrateur", adm["id"], 0, 38), ("Laura Petit", U["l.petit"], 1, 38), ("Karim Diallo", U["k.diallo"], 2, 38), ("Marc (prestataire)", None, 6, 31)):
            inserer("presence", dict(seance_id=s, utilisateur_id=uid, nom=nom, invite=0 if uid else 1, arrivee=ecrire_date(a + dt.timedelta(minutes=x)), depart=ecrire_date(a + dt.timedelta(minutes=y))))
        for k, (nom, uid, t) in enumerate((("Laura Petit", U["l.petit"], "Bonjour à tous"), ("Marc (prestataire)", None, "Je vous envoie la grille tarifaire par courriel."), ("Karim Diallo", U["k.diallo"], "Samedi me convient."))):
            inserer("message", dict(reunion_id=r, seance_id=s, auteur_id=uid, nom=nom, date=ecrire_date(a + dt.timedelta(minutes=3 + 7 * k)), texte=t))
        inserer("sondage", dict(reunion_id=r, seance_id=s, question="Quel jour pour la bascule ?", options=json.dumps(["Samedi matin", "Dimanche soir"]), votes="[3, 1]", votants=4, date=ecrire_date(a + dt.timedelta(minutes=20))))
