# -*- coding: utf-8 -*-
"""Socle MCIE : pièces jointes (fichiers rangés hors du site web, noms aléatoires)."""
import mimetypes
import re
import secrets

from . import core
from . import registre as S
from .core import Erreur, inserer, journal, maintenant, param, tous, un

AFFICHABLES = {"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf", "text/plain"}


def acces(u, objet, i, ecrire=False):
    """Droit sur l'objet auquel la pièce est attachée."""
    if objet in S.ACCES_DOC:
        return S.ACCES_DOC[objet](u, i, ecrire)
    from . import objets
    o = objets.objet(objet)
    if not o.get("docs"):
        raise Erreur("Pas de pièce jointe sur cet objet.")
    objets.exiger(u, o, ecrire)
    objets.lire(u, objet, i)


def ajouter(u, objet, i, nom, contenu, verifier=True):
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
    d = inserer("document", dict(objet=objet, objet_id=i, nom=nom, fichier=f, taille=len(contenu), mime=mimetypes.guess_type(nom)[0] or "application/octet-stream",
                                 auteur_id=(u or {}).get("id"), date=maintenant()))
    journal(u, "document ajouté", objet, i, nom)
    return d


def liste(u, objet, i):
    return tous("SELECT d.id,d.nom,d.taille,d.mime,d.date,d.auteur_id FROM document d WHERE objet=? AND objet_id=? ORDER BY id", objet, i)


def _verifie(u, i, ecrire=False):
    d = un("SELECT * FROM document WHERE id=?", i)
    if not d:
        raise Erreur("Document introuvable.", 404)
    acces(u, d["objet"], d["objet_id"], ecrire)
    return d


def ouvrir(u, i):
    d = _verifie(u, i)
    f = core.DOCS / d["fichier"]
    if not f.is_file():
        raise Erreur("Fichier absent du disque.", 404)
    return d, f.read_bytes(), d["mime"] in AFFICHABLES


def supprimer(u, i):
    d = _verifie(u, i, True)
    (core.DOCS / d["fichier"]).unlink(missing_ok=True)
    core.executer("DELETE FROM document WHERE id=?", i)


def supprimer_tout(objet, i):
    for d in tous("SELECT * FROM document WHERE objet=? AND objet_id=?", objet, i):
        (core.DOCS / d["fichier"]).unlink(missing_ok=True)
    core.executer("DELETE FROM document WHERE objet=? AND objet_id=?", objet, i)
