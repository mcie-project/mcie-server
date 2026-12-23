# -*- coding: utf-8 -*-
"""MCIE ITSM : pièces jointes (fichiers rangés hors du site web, noms aléatoires)."""
import mimetypes
import re
import secrets

from . import core
from . import schema as S
from .core import Erreur, inserer, journal, maintenant, param, tous, un

AFFICHABLES = {"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf", "text/plain"}


def _dossier(objet):
    """Tous les genres de matériel partagent le même identifiant."""
    return "actif" if objet in S.GENRES else objet


def acces(u, objet, i, ecrire=False):
    """Droit sur l'objet auquel la pièce est attachée."""
    if objet == "itil":
        from . import itil
        t = itil.charger(u, i)
        if ecrire and t["statut"] in ("clos",) and u["profil"] == "demandeur":
            raise Erreur("Ticket clos.")
        if ecrire and u["profil"] == "observateur" and not itil.implique(u, i):
            raise Erreur("Accès refusé.", 403)
        return
    from . import objets
    o = objets.objet(objet)
    if objet == "kb_article" and not ecrire and u["profil"] == "demandeur":
        if core.val("SELECT 1 FROM kb_article WHERE id=? AND faq=1", i):
            return
    objets.exiger(u, o, ecrire)
    if not o.get("docs"):
        raise Erreur("Pas de pièce jointe sur cet objet.")
    if not core.val("SELECT 1 FROM %s WHERE id=?" % o["table"], i):
        raise Erreur("Objet introuvable.", 404)


def ajouter(u, objet, i, nom, contenu, prive=False, verifier=True):
    if verifier:
        acces(u, objet, i, True)
    if not contenu:
        raise Erreur("Fichier vide.")
    if len(contenu) > param("taille_max_mo") * 1048576:
        raise Erreur("Fichier trop volumineux (%d Mo maximum)." % param("taille_max_mo"))
    nom = re.sub(r"[\x00-\x1f/\\]", "_", nom or "fichier").strip()[-180:] or "fichier"
    f = secrets.token_hex(16)
    core.DOCS.mkdir(parents=True, exist_ok=True)
    (core.DOCS / f).write_bytes(contenu)
    d = inserer("document", dict(objet=_dossier(objet), objet_id=i, nom=nom, fichier=f, taille=len(contenu), mime=mimetypes.guess_type(nom)[0] or "application/octet-stream",
                                 auteur_id=(u or {}).get("id"), date=maintenant(), prive=1 if prive else 0))
    if objet != "itil":
        journal(u, "document ajouté", objet, i, nom)
    return d


def liste(u, objet, i):
    r = tous("SELECT d.id,d.nom,d.taille,d.mime,d.date,d.prive,d.auteur_id FROM document d WHERE objet=? AND objet_id=? ORDER BY id", _dossier(objet), i)
    return [x for x in r if not (x["prive"] and u["profil"] == "demandeur")]


def _verifie(u, i, ecrire=False):
    d = un("SELECT * FROM document WHERE id=?", i)
    if not d:
        raise Erreur("Document introuvable.", 404)
    acces(u, d["objet"], d["objet_id"], ecrire)
    if d["prive"] and u["profil"] == "demandeur":
        raise Erreur("Accès refusé.", 403)
    return d


def ouvrir(u, i):
    d = _verifie(u, i)
    f = core.DOCS / d["fichier"]
    if not f.is_file():
        raise Erreur("Fichier absent du disque.", 404)
    return d, f.read_bytes(), d["mime"] in AFFICHABLES


def supprimer(u, i):
    d = _verifie(u, i, True)
    if u["profil"] in ("demandeur", "observateur") and d["auteur_id"] != u["id"]:
        raise Erreur("Accès refusé.", 403)
    (core.DOCS / d["fichier"]).unlink(missing_ok=True)
    core.executer("DELETE FROM document WHERE id=?", i)


def supprimer_tout(objet, i):
    for d in tous("SELECT * FROM document WHERE objet=? AND objet_id=?", _dossier(objet), i):
        (core.DOCS / d["fichier"]).unlink(missing_ok=True)
    core.executer("DELETE FROM document WHERE objet=? AND objet_id=?", _dossier(objet), i)
