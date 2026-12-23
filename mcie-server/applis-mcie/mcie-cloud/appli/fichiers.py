# -*- coding: utf-8 -*-
"""MCIE Cloud : dossiers, fichiers, droits, versions, corbeille, partages et liens publics.
Le contenu est rangé dans DATA/fichiers sous un nom au hasard, jamais modifié : une nouvelle version est un nouveau fichier."""
import datetime as dt
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import shutil
import threading
import time
import unicodedata
import zipfile

from mcsocle import core, server
from mcsocle import registre as S
from mcsocle.core import Erreur, ecrire_date, executer, groupes_de, inserer, journal, lire_date, maintenant, modifier, nom_de, notifier, param, sans_accent, tous, tx, un, val
from mcsocle.objets import nom_ref
from mcsocle.server import Brut, route

VU = "n.corbeille IS NULL"
APERCU = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp", "application/pdf"}
MEDIAS = ("audio/", "video/")
TEXTES = {".txt", ".md", ".csv", ".log", ".ini", ".conf", ".cfg", ".json", ".xml", ".yml", ".yaml", ".html", ".css", ".js", ".py", ".sh", ".ps1", ".bat", ".sql", ".php", ".c", ".h", ".java", ".toml", ".env", ".srt", ".tex"}
TEXTE_MAX = 2 * 1048576
mimetypes.add_type("text/markdown", ".md")
ECRITURE = threading.Lock()


def dossier(nom):
    d = core.DATA / nom
    d.mkdir(exist_ok=True, mode=0o750)
    return d


def chemin(blob):
    return dossier("fichiers") / blob[:2] / blob


def blob_neuf():
    b = secrets.token_hex(16)
    (dossier("fichiers") / b[:2]).mkdir(exist_ok=True)
    return b


def nettoyer(nom):
    n = unicodedata.normalize("NFC", str(nom or "")).strip().rstrip(". ")
    if not n or n in (".", "..") or re.search(r'[/\\\x00-\x1f]', n):
        raise Erreur("Nom invalide.")
    if len(n.encode()) > 240:
        raise Erreur("Ce nom est trop long.")
    return n


# ------------------------------------------------------------------ droits
def ancetres(n):
    """Le nœud puis ses dossiers parents."""
    r = [n]
    while r[-1]["parent_id"] and len(r) < 200:
        p = un("SELECT * FROM noeud WHERE id=?", r[-1]["parent_id"])
        if not p:
            break
        r.append(p)
    return r


def droit(u, n):
    """3 propriétaire, 2 modification, 1 lecture, 0 rien."""
    if n["proprietaire_id"] == u["id"]:
        return 3
    a = ancetres(n)
    if any(x["corbeille"] for x in a):
        return 0
    g = groupes_de(u["id"])
    ids = [x["id"] for x in a]
    l = tous("SELECT droits FROM partage WHERE type<>'lien' AND noeud_id IN (%s) AND (utilisateur_id=? OR groupe_id IN (%s))" % (",".join("?" * len(ids)), ",".join("?" * len(g))), *ids, u["id"], *g)
    return max([2 if x["droits"] == "ecriture" else 1 for x in l], default=0)


def noeud(u, i, mini=1, corbeille=False):
    n = un("SELECT * FROM noeud WHERE id=?", int(i))
    d = droit(u, n) if n else 0
    if not d or (n["corbeille"] or any(x["corbeille"] for x in ancetres(n))) and not corbeille:
        raise Erreur("Fichier ou dossier introuvable.", 404)
    if d < mini:
        raise Erreur("Vous pouvez seulement lire ce partage." if mini == 2 else "Seul le propriétaire peut faire cela.", 403)
    return n


def descend(n, corbeille=False):
    """Tous les nœuds contenus, le dossier compris."""
    return tous("WITH RECURSIVE d(id) AS (SELECT ? UNION ALL SELECT n.id FROM noeud n JOIN d ON n.parent_id=d.id) SELECT n.* FROM noeud n JOIN d ON d.id=n.id" + ("" if corbeille else " WHERE n.corbeille IS NULL"), n["id"])


def fiche(n, u=None):
    d = {k: n[k] for k in ("id", "parent_id", "nom", "dossier", "taille", "mime", "etag", "modifie", "cree", "proprietaire_id")}
    if n["dossier"]:
        d["taille"] = val("WITH RECURSIVE d(id) AS (SELECT ? UNION ALL SELECT n.id FROM noeud n JOIN d ON n.parent_id=d.id AND n.corbeille IS NULL) SELECT coalesce(sum(n.taille),0) FROM noeud n JOIN d ON d.id=n.id", n["id"])
    d["texte"] = not n["dossier"] and n["taille"] <= TEXTE_MAX and (os.path.splitext(n["nom"])[1].lower() in TEXTES or (n["mime"] or "").startswith("text/"))
    d["apercu"] = not n["dossier"] and (n["mime"] in APERCU or (n["mime"] or "").startswith(MEDIAS))
    d["image"] = (n["mime"] or "") in APERCU and n["mime"] != "application/pdf"
    if u:
        d["partage"] = val("SELECT count(*) FROM partage WHERE noeud_id=? AND type<>'lien'", n["id"])
        d["lien"] = val("SELECT count(*) FROM partage WHERE noeud_id=? AND type='lien'", n["id"])
        d["favori"] = bool(val("SELECT 1 FROM favori WHERE noeud_id=? AND utilisateur_id=?", n["id"], u["id"]))
        d["etiquettes"] = [e["nom"] for e in tous("SELECT nom FROM etiquette WHERE noeud_id=? ORDER BY nom", n["id"])]
        if n["proprietaire_id"] != u["id"]:
            d["proprietaire"] = nom_ref("utilisateur", n["proprietaire_id"])
    return d


def noter(u, n, texte, nom=None):
    inserer("activite", dict(noeud_id=n["id"], proprietaire_id=n["proprietaire_id"], auteur_id=u["id"] if u else None, auteur=nom or (nom_de(u) if u else "Invité"), date=maintenant(), texte=texte))


# ------------------------------------------------------------------ espace utilisé
def utilise(uid):
    return val("SELECT coalesce(sum(taille),0) FROM noeud WHERE proprietaire_id=?", uid) + val("SELECT coalesce(sum(v.taille),0) FROM version v JOIN noeud n ON n.id=v.noeud_id WHERE n.proprietaire_id=?", uid)


def quota(uid):
    q = val("SELECT quota_go FROM utilisateur WHERE id=?", uid)
    return int(param("quota_go") if q is None or q == "" else q) * 1073741824


def place(uid, plus):
    if plus > int(param("fichier_max_go")) * 1073741824:
        raise Erreur("Fichier trop gros : %s Go au maximum." % param("fichier_max_go"), 413)
    q = quota(uid)
    if q and utilise(uid) + plus > q:
        raise Erreur("Il n'y a plus assez de place dans l'espace de %s." % nom_ref("utilisateur", uid), 507)
    if shutil.disk_usage(str(core.DATA)).free < plus + 200 * 1048576:
        raise Erreur("Le disque du serveur est presque plein.", 507)


# ------------------------------------------------------------------ opérations de base
def existe(prop, parent, nom):
    return un("SELECT * FROM noeud WHERE proprietaire_id=? AND parent_id IS ? AND nom=? COLLATE NOCASE AND corbeille IS NULL", prop, parent, nom)


def libre(prop, parent, nom):
    """« nom (2).txt » si le nom est pris."""
    b, e = os.path.splitext(nom)
    n, k = nom, 2
    while existe(prop, parent, n):
        n = "%s (%d)%s" % (b, k, e)
        k += 1
    return n


def creer_dossier(u, prop, parent, nom):
    nom = nettoyer(nom)
    if existe(prop, parent, nom):
        raise Erreur("« %s » existe déjà ici." % nom, 409)
    m = maintenant()
    i = inserer("noeud", dict(parent_id=parent, proprietaire_id=prop, nom=nom, dossier=1, taille=0, etag=secrets.token_hex(8), cree=m, modifie=m, auteur_id=u["id"] if u else None))
    n = un("SELECT * FROM noeud WHERE id=?", i)
    noter(u, n, "a créé le dossier")
    return n


def ranger(u, prop, parent, nom, source, taille, remplacer=True, auteur=None):
    """Fait entrer un fichier déjà écrit sur le disque (source) dans l'espace ; l'ancien contenu devient une version."""
    nom = nettoyer(nom)
    with ECRITURE, tx():
        place(prop, taille)
        a = existe(prop, parent, nom)
        if a and a["dossier"]:
            raise Erreur("Un dossier porte déjà le nom « %s »." % nom, 409)
        if a and not remplacer:
            nom, a = libre(prop, parent, nom), None
        b, m = blob_neuf(), maintenant()
        os.replace(source, chemin(b))
        os.chmod(chemin(b), 0o640)
        d = dict(blob=b, taille=taille, mime=mimetypes.guess_type(nom)[0] or "application/octet-stream", etag=secrets.token_hex(8), modifie=m, auteur_id=u["id"] if u else None)
        if a:
            if a["taille"]:
                inserer("version", dict(noeud_id=a["id"], blob=a["blob"], taille=a["taille"], date=a["modifie"], auteur_id=a["auteur_id"]))
            else:
                jeter([a["blob"]])
            modifier("noeud", a["id"], d)
            i = a["id"]
        else:
            i = inserer("noeud", dict(d, parent_id=parent, proprietaire_id=prop, nom=nom, dossier=0, cree=m))
        n = un("SELECT * FROM noeud WHERE id=?", i)
        noter(u, n, "a modifié le contenu" if a else "a ajouté le fichier", auteur)
    return n


def jeter(blobs):
    for b in blobs:
        if b:
            chemin(b).unlink(missing_ok=True)
            (dossier("miniatures") / b).unlink(missing_ok=True)


def effacer(n):
    """Suppression définitive."""
    l = descend(n, True)
    ids = [x["id"] for x in l]
    bs = [x["blob"] for x in l]
    with tx():
        for k in range(0, len(ids), 400):
            p = ids[k:k + 400]
            z = ",".join("?" * len(p))
            bs += [v["blob"] for v in tous("SELECT blob FROM version WHERE noeud_id IN (%s)" % z, *p)]
            for t in ("version", "partage", "favori", "etiquette", "commentaire", "activite"):
                executer("DELETE FROM %s WHERE noeud_id IN (%s)" % (t, z), *p)
            executer("DELETE FROM noeud WHERE id IN (%s)" % z, *p)
    jeter(bs)
    return len(ids)


def a_la_corbeille(u, n):
    modifier("noeud", n["id"], dict(corbeille=maintenant()))
    noter(u, n, "a mis à la corbeille")


def deplacer(u, n, parent, nom=None, remplacer=False):
    """parent : nœud dossier ou None (racine du propriétaire)."""
    pid = parent["id"] if parent else None
    nom = nettoyer(nom or n["nom"])
    prop = parent["proprietaire_id"] if parent else n["proprietaire_id"] if n["proprietaire_id"] == u["id"] else u["id"]
    if parent and any(x["id"] == n["id"] for x in ancetres(parent)):
        raise Erreur("Un dossier ne peut pas être déplacé dans lui-même.")
    with ECRITURE, tx():
        a = existe(prop, pid, nom)
        if a and a["id"] != n["id"]:
            if not remplacer:
                raise Erreur("« %s » existe déjà à cet endroit." % nom, 409)
            a_la_corbeille(u, a)
        l = descend(n, True)
        if prop != n["proprietaire_id"]:
            place(prop, sum(x["taille"] for x in l))
            for x in l:
                executer("UPDATE noeud SET proprietaire_id=? WHERE id=?", prop, x["id"])
        modifier("noeud", n["id"], dict(parent_id=pid, nom=nom, etag=secrets.token_hex(8), **({} if n["dossier"] or nom == n["nom"] else dict(mime=mimetypes.guess_type(nom)[0] or "application/octet-stream"))))
        noter(u, dict(n, proprietaire_id=prop), "a renommé « %s » en « %s »" % (n["nom"], nom) if nom != n["nom"] else "a déplacé l'élément")
    return un("SELECT * FROM noeud WHERE id=?", n["id"])


def copier(u, n, parent, nom=None, remplacer=False):
    pid, prop = (parent["id"], parent["proprietaire_id"]) if parent else (None, u["id"])
    if parent and n["dossier"] and any(x["id"] == n["id"] for x in ancetres(parent)):
        raise Erreur("Un dossier ne peut pas être copié dans lui-même.")
    nom = nettoyer(nom or n["nom"])
    place(prop, sum(x["taille"] for x in descend(n)))
    with ECRITURE, tx():
        a = existe(prop, pid, nom)
        if a and remplacer:
            a_la_corbeille(u, a)
        else:
            nom = libre(prop, pid, nom)

        def une(x, p, nm):
            b, m = None, maintenant()
            if not x["dossier"]:
                b = blob_neuf()
                try:
                    os.link(chemin(x["blob"]), chemin(b))        # même contenu sur le disque, sans prendre de place en plus
                except OSError:
                    shutil.copyfile(chemin(x["blob"]), chemin(b))
            i = inserer("noeud", dict(parent_id=p, proprietaire_id=prop, nom=nm, dossier=x["dossier"], taille=x["taille"], mime=x["mime"], blob=b, etag=secrets.token_hex(8), cree=m, modifie=m, auteur_id=u["id"]))
            for e in tous("SELECT * FROM noeud WHERE parent_id=? AND corbeille IS NULL", x["id"]) if x["dossier"] else ():
                une(e, i, e["nom"])
            return i
        i = une(n, pid, nom)
    r = un("SELECT * FROM noeud WHERE id=?", i)
    noter(u, r, "a copié depuis « %s »" % n["nom"])
    return r


# ------------------------------------------------------------------ API : parcourir
def _tri(l):
    return sorted(l, key=lambda n: (not n["dossier"], sans_accent(n["nom"])))


def recus(u):
    """Éléments partagés avec l'utilisateur."""
    g = groupes_de(u["id"])
    return tous("SELECT DISTINCT n.* FROM partage p JOIN noeud n ON n.id=p.noeud_id WHERE %s AND n.proprietaire_id<>? AND p.type<>'lien' AND (p.utilisateur_id=? OR p.groupe_id IN (%s))" % (VU, ",".join("?" * len(g))), u["id"], u["id"], *g)


@route("GET", "fichiers")
def lister(h, u, q, x):
    v, r = q.get("vue"), dict(chemin=[], droit=3)
    if v == "recus":
        l = [n for n in recus(u) if droit(u, n)]
        r["droit"] = 1
    elif v == "partages":
        l = tous("SELECT DISTINCT n.* FROM partage p JOIN noeud n ON n.id=p.noeud_id WHERE %s AND n.proprietaire_id=?" % VU, u["id"])
    elif v == "favoris":
        l = [n for n in tous("SELECT n.* FROM favori f JOIN noeud n ON n.id=f.noeud_id WHERE f.utilisateur_id=? AND " + VU, u["id"]) if droit(u, n) and not any(a["corbeille"] for a in ancetres(n))]
    elif v == "recents":
        l = [n for n in tous("SELECT n.* FROM noeud n WHERE n.dossier=0 AND n.proprietaire_id=? AND %s ORDER BY n.modifie DESC LIMIT 80" % VU, u["id"]) if not any(a["corbeille"] for a in ancetres(n))][:50]
        return dict(r, fichiers=[fiche(n, u) for n in l])
    elif v == "corbeille":
        l = tous("SELECT n.* FROM noeud n WHERE n.proprietaire_id=? AND n.corbeille IS NOT NULL ORDER BY n.corbeille DESC LIMIT 500", u["id"])
        return dict(r, fichiers=[dict(fiche(n), corbeille=n["corbeille"], origine="/".join(a["nom"] for a in ancetres(n)[:0:-1])) for n in l], jours=param("corbeille_jours"))
    elif q.get("etiquette"):
        l = [n for n in tous("SELECT n.* FROM etiquette e JOIN noeud n ON n.id=e.noeud_id WHERE e.nom=? AND " + VU, q["etiquette"]) if droit(u, n)]
    elif q.get("dossier"):
        n = noeud(u, q["dossier"])
        if not n["dossier"]:
            raise Erreur("Ce n'est pas un dossier.")
        a = ancetres(n)
        if n["proprietaire_id"] != u["id"]:                    # le chemin commence au premier dossier que l'on peut voir
            a = [z for z in a if droit(u, z)]
        r.update(chemin=[dict(id=z["id"], nom=z["nom"]) for z in a[::-1]], droit=droit(u, n), dossier=n["id"], recu=n["proprietaire_id"] != u["id"])
        l = tous("SELECT * FROM noeud WHERE parent_id=? AND corbeille IS NULL", n["id"])
    else:
        l = tous("SELECT * FROM noeud WHERE parent_id IS NULL AND proprietaire_id=? AND corbeille IS NULL", u["id"])
    return dict(r, fichiers=[fiche(n, u) for n in _tri(l)])


@route("GET", "dossiers")
def dossiers(h, u, q, x):
    """Arborescence pour choisir une destination."""
    p = q.get("dossier")
    if p:
        n = noeud(u, p)
        l = tous("SELECT * FROM noeud WHERE parent_id=? AND dossier=1 AND corbeille IS NULL", n["id"])
    else:
        l = tous("SELECT * FROM noeud WHERE parent_id IS NULL AND proprietaire_id=? AND dossier=1 AND corbeille IS NULL", u["id"]) + [n for n in recus(u) if n["dossier"] and droit(u, n) > 1]
    return [dict(id=n["id"], nom=n["nom"], recu=n["proprietaire_id"] != u["id"]) for n in _tri(l)]


@route("GET", "espace")
def espace(h, u, q, x):
    return dict(utilise=utilise(u["id"]), quota=quota(u["id"]))


@route("GET", r"fichiers/(\d+)")
def details(h, u, q, x, i):
    n = noeud(u, i)
    d = dict(fiche(n, u), droit=droit(u, n), auteur=nom_ref("utilisateur", n["auteur_id"]), proprietaire=nom_ref("utilisateur", n["proprietaire_id"]))
    d["versions"] = [dict(v, auteur=nom_ref("utilisateur", v["auteur_id"])) for v in tous("SELECT id,taille,date,auteur_id FROM version WHERE noeud_id=? ORDER BY id DESC", n["id"])]
    d["commentaires"] = [dict(k, auteur=nom_ref("utilisateur", k["auteur_id"]), mien=k["auteur_id"] == u["id"]) for k in tous("SELECT * FROM commentaire WHERE noeud_id=? ORDER BY id", n["id"])]
    d["activite"] = tous("SELECT auteur,date,texte FROM activite WHERE noeud_id=? ORDER BY id DESC LIMIT 40", n["id"])
    d["partages"] = [dict(id=p["id"], type=p["type"], nom=nom_ref("utilisateur", p["utilisateur_id"]) or nom_ref("groupe", p["groupe_id"]), jeton=p["jeton"], droits=p["droits"], mdp=bool(p["mdp_hash"]), expire=p["expire"], vues=p["vues"])
                     for p in tous("SELECT * FROM partage WHERE noeud_id=? ORDER BY id", n["id"])] if d["droit"] == 3 else []
    d["chemin"] = [dict(id=z["id"], nom=z["nom"]) for z in ancetres(n)[:0:-1] if droit(u, z)]
    return d


@route("POST", "fichiers")
def agir(h, u, q, x):
    """Actions sur une sélection."""
    a, ids = x.get("action"), [int(i) for i in (x.get("ids") or [])][:2000]
    if a == "dossier":
        p = noeud(u, x["parent"], 2) if x.get("parent") else None
        return dict(id=creer_dossier(u, p["proprietaire_id"] if p else u["id"], p["id"] if p else None, x.get("nom"))["id"])
    if a == "texte":
        p = noeud(u, x["parent"], 2) if x.get("parent") else None
        nom = nettoyer(x.get("nom"))
        if "." not in nom:
            nom += ".md"
        pr, pi = (p["proprietaire_id"], p["id"]) if p else (u["id"], None)
        if existe(pr, pi, nom):
            raise Erreur("« %s » existe déjà ici." % nom, 409)
        t = dossier("envois") / secrets.token_hex(12)
        t.write_bytes(b"")
        return dict(id=ranger(u, pr, pi, nom, t, 0)["id"])
    if not ids and a != "vider":
        raise Erreur("Aucun élément choisi.")
    if a in ("deplacer", "copier"):
        p = noeud(u, x["vers"], 2) if x.get("vers") else None
        if p and not p["dossier"]:
            raise Erreur("La destination n'est pas un dossier.")
        for i in ids:
            if a == "copier":
                copier(u, noeud(u, i), p)
            else:
                n = noeud(u, i, 2)
                if droit(u, n) < 3 and any(r["id"] == n["id"] for r in recus(u)):
                    raise Erreur("« %s » est partagé avec vous : seul son propriétaire peut le déplacer." % n["nom"], 403)
                deplacer(u, n, p)
    elif a == "renommer":
        n = noeud(u, ids[0], 2)
        p = un("SELECT * FROM noeud WHERE id=?", n["parent_id"]) if n["parent_id"] else None
        if not p and n["proprietaire_id"] != u["id"]:
            raise Erreur("Seul le propriétaire peut renommer cet élément.", 403)
        deplacer(u, n, p, x.get("nom"))
    elif a == "supprimer":
        for i in ids:
            n = noeud(u, i, 2)
            if n["proprietaire_id"] != u["id"] and any(r["id"] == n["id"] for r in recus(u)):
                raise Erreur("« %s » est partagé avec vous : seul son propriétaire peut le supprimer." % n["nom"], 403)
            a_la_corbeille(u, n)
    elif a in ("restaurer", "effacer"):
        for i in ids:
            n = noeud(u, i, 3, True)
            if not n["corbeille"]:
                raise Erreur("Cet élément n'est pas dans la corbeille.")
            if a == "effacer":
                effacer(n)
            else:
                p = n["parent_id"] if n["parent_id"] and not any(z["corbeille"] for z in ancetres(n)[1:]) else None
                modifier("noeud", n["id"], dict(corbeille=None, parent_id=p, nom=libre(n["proprietaire_id"], p, n["nom"])))
                noter(u, n, "a restauré depuis la corbeille")
    elif a == "vider":
        for n in tous("SELECT * FROM noeud WHERE proprietaire_id=? AND corbeille IS NOT NULL", u["id"]):
            if un("SELECT 1 z FROM noeud WHERE id=?", n["id"]):
                effacer(n)
    elif a == "favori":
        for i in ids:
            noeud(u, i)
            executer("INSERT OR IGNORE INTO favori VALUES(?,?)" if x.get("oui") else "DELETE FROM favori WHERE utilisateur_id=? AND noeud_id=?", u["id"], i)
    elif a == "etiquettes":
        n = noeud(u, ids[0], 2)
        executer("DELETE FROM etiquette WHERE noeud_id=?", n["id"])
        for e in {str(z).strip().lower()[:40] for z in x.get("noms") or [] if str(z).strip()}:
            executer("INSERT OR IGNORE INTO etiquette VALUES(?,?)", n["id"], e)
    elif a == "commenter":
        n, t = noeud(u, ids[0]), str(x.get("texte") or "").strip()[:5000]
        if not t:
            raise Erreur("Écrivez un commentaire.")
        inserer("commentaire", dict(noeud_id=n["id"], auteur_id=u["id"], date=maintenant(), texte=t))
        if n["proprietaire_id"] != u["id"]:
            notifier(n["proprietaire_id"], "%s a commenté « %s »" % (nom_de(u), n["nom"]), "fichier/%d" % n["id"])
    elif a == "decommenter":
        executer("DELETE FROM commentaire WHERE id=? AND noeud_id=? AND auteur_id=?", int(x.get("commentaire") or 0), ids[0], u["id"])
    elif a in ("version_restaurer", "version_effacer"):
        n = noeud(u, ids[0], 2)
        v = un("SELECT * FROM version WHERE id=? AND noeud_id=?", int(x.get("version") or 0), n["id"])
        if not v:
            raise Erreur("Version introuvable.", 404)
        with tx():
            executer("DELETE FROM version WHERE id=?", v["id"])
            if a == "version_restaurer":
                inserer("version", dict(noeud_id=n["id"], blob=n["blob"], taille=n["taille"], date=n["modifie"], auteur_id=n["auteur_id"]))
                modifier("noeud", n["id"], dict(blob=v["blob"], taille=v["taille"], modifie=maintenant(), auteur_id=u["id"], etag=secrets.token_hex(8)))
                noter(u, n, "a restauré la version du %s" % v["date"])
        if a == "version_effacer":
            jeter([v["blob"]])
    else:
        raise Erreur("Action inconnue.")
    return dict(ok=True)


# ------------------------------------------------------------------ envoi par morceaux, avec reprise
def commencer_envoi(u, lien, prop, parent, x):
    t = int(x.get("taille") or 0)
    if t < 0:
        raise Erreur("Taille invalide.")
    nom = nettoyer(str(x.get("nom") or "").replace("\\", "/").split("/")[-1])
    place(prop, t)
    j = secrets.token_urlsafe(24)
    inserer("envoi", dict(jeton=j, utilisateur_id=u["id"] if u else None, lien_id=lien, parent_id=parent, proprietaire_id=prop, nom=nom, taille=t, date=time.time()))
    (dossier("envois") / j).write_bytes(b"")
    return dict(jeton=j, morceau=8388608)


def sous_dossiers(u, prop, parent, chemin_):
    """Crée au besoin les dossiers d'un envoi de dossier (« photos/2026 »)."""
    for nom in [z for z in str(chemin_ or "").replace("\\", "/").split("/") if z][:40]:
        n = existe(prop, parent, nettoyer(nom))
        if n and not n["dossier"]:
            raise Erreur("« %s » existe déjà et n'est pas un dossier." % nom, 409)
        parent = (n or creer_dossier(u, prop, parent, nom))["id"]
    return parent


@route("POST", "envoi")
def envoi_debut(h, u, q, x):
    p = noeud(u, x["parent"], 2) if x.get("parent") else None
    pr, pi = (p["proprietaire_id"], p["id"]) if p else (u["id"], None)
    with ECRITURE:
        pi = sous_dossiers(u, pr, pi, x.get("dossier"))
    return commencer_envoi(u, None, pr, pi, x)


def recevoir(h, e, q, u, auteur=None, remplacer=True):
    f = dossier("envois") / e["jeton"]
    pos, n = int(q.get("pos") or 0), int(h.headers.get("Content-Length") or 0)
    recu = f.stat().st_size if f.exists() else 0
    if pos != recu:
        h.rfile.read(min(n, 16777216))
        return h.envoyer(409, dict(erreur="Reprise nécessaire", pos=recu))
    if n < 0 or n > 16777216 or pos + n > e["taille"]:
        raise Erreur("Morceau trop gros.", 413)
    with open(f, "ab") as s:
        reste = n
        while reste:
            b = h.rfile.read(min(262144, reste))
            if not b:
                raise Erreur("Envoi interrompu.")
            s.write(b)
            reste -= len(b)
    h.close_connection = False
    if pos + n < e["taille"]:
        return h.envoyer(200, dict(pos=pos + n))
    d = ranger(u, e["proprietaire_id"], e["parent_id"], e["nom"], f, e["taille"], remplacer, auteur)
    executer("DELETE FROM envoi WHERE jeton=?", e["jeton"])
    if not u:
        notifier(e["proprietaire_id"], "%s a déposé « %s »" % (auteur or "Un invité", d["nom"]), "fichier/%d" % d["id"])
    return h.envoyer(200, dict(fini=True, id=d["id"] if u else None))


@route("PUT", r"envoi/([\w-]+)", flux=True)
def envoi_suite(h, u, q, x, j):
    e = un("SELECT * FROM envoi WHERE jeton=? AND utilisateur_id=?", j, u["id"])
    if not e:
        raise Erreur("Envoi inconnu ou expiré.", 404)
    return recevoir(h, e, q, u)


# ------------------------------------------------------------------ lecture du contenu
def servir(h, n, q, blob=None, nom=None):
    mime = n["mime"] or ""
    voir = q.get("voir") == "1" and (mime in APERCU or mime.startswith(MEDIAS))
    return h.envoyer_fichier(chemin(blob or n["blob"]), mime if voir else "application/octet-stream", nom or n["nom"], voir, (("ETag", '"%s"' % n["etag"]),) if not blob else ())


@route("GET", r"contenu/(\d+)", flux=True)
def contenu(h, u, q, x, i):
    h.close_connection = False
    n = noeud(u, i, 1, True)
    if n["dossier"]:
        return zipper(h, [n], n["nom"])
    if q.get("version"):
        v = un("SELECT * FROM version WHERE id=? AND noeud_id=?", int(q["version"]), n["id"])
        if not v:
            raise Erreur("Version introuvable.", 404)
        b, e = os.path.splitext(n["nom"])
        return servir(h, n, q, v["blob"], "%s (%s)%s" % (b, v["date"][:16].replace(":", "h"), e))
    return servir(h, n, q)


@route("GET", "zip", flux=True)
def zip_selection(h, u, q, x):
    return zipper(h, [noeud(u, i) for i in q.get("ids", "").split(",")[:500]], "fichiers")


class _Flux:
    """Sortie sans retour en arrière pour zipfile."""

    def __init__(self, h):
        self.h, self.n = h, 0

    def write(self, b):
        self.h.wfile.write(b)
        self.n += len(b)
        return len(b)

    def flush(self):
        pass


def zipper(h, l, nom):
    import urllib.parse
    h.close_connection = True
    h.send_response(200)
    for k, v in (("Content-Type", "application/zip"), ("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(nom + ".zip")), ("Connection", "close"), ("X-Content-Type-Options", "nosniff")):
        h.send_header(k, v)
    h.end_headers()
    with zipfile.ZipFile(_Flux(h), "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        def une(n, base):
            c = base + n["nom"]
            if n["dossier"]:
                z.writestr(c + "/", b"")
                for e in tous("SELECT * FROM noeud WHERE parent_id=? AND corbeille IS NULL", n["id"]):
                    une(e, c + "/")
            else:
                z.write(chemin(n["blob"]), c)
        for n in l:
            une(n, "")


@route("GET", r"miniature/(\d+)")
def miniature(h, u, q, x, i):
    return vignette(noeud(u, i))


def vignette(n):
    f = dossier("miniatures") / (n["blob"] or "x")
    if not f.is_file():
        try:
            from PIL import Image, ImageOps
        except ImportError:
            raise Erreur("Miniatures indisponibles.", 404)
        if n["mime"] not in APERCU or n["mime"] == "application/pdf" or n["taille"] > 40 * 1048576:
            raise Erreur("Pas de miniature.", 404)
        Image.MAX_IMAGE_PIXELS = 60000000
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("error")                      # une image géante est refusée, pas décompressée
                with Image.open(chemin(n["blob"])) as im:
                    im.draft("RGB", (640, 640))
                    im = ImageOps.exif_transpose(im)
                    im.thumbnail((320, 320))
                    im.convert("RGB").save(str(f) + ".tmp", "JPEG", quality=80)
            os.replace(str(f) + ".tmp", f)
        except Exception:
            raise Erreur("Image illisible.", 404)
    return Brut(f.read_bytes(), "image/jpeg", "m.jpg", True)


@route("GET", r"texte/(\d+)")
def texte_lire(h, u, q, x, i):
    n = noeud(u, i)
    if n["dossier"] or n["taille"] > TEXTE_MAX:
        raise Erreur("Ce fichier ne s'ouvre pas dans l'éditeur.")
    b = chemin(n["blob"]).read_bytes()
    for c in ("utf-8-sig", "cp1252"):
        try:
            return dict(texte=b.decode(c), etag=n["etag"], droit=droit(u, n), nom=n["nom"])
        except UnicodeDecodeError:
            continue
    raise Erreur("Ce fichier n'est pas du texte.")


@route("PUT", r"texte/(\d+)")
def texte_ecrire(h, u, q, x, i):
    n = noeud(u, i, 2)
    if x.get("etag") != n["etag"] and not x.get("forcer"):
        raise Erreur("Ce fichier a été modifié entre-temps par %s. Copiez votre texte, puis rouvrez le fichier." % (nom_ref("utilisateur", n["auteur_id"]) or "quelqu'un d'autre"), 409)
    b = str(x.get("texte") or "").encode()
    if len(b) > TEXTE_MAX:
        raise Erreur("Texte trop long.")
    t = dossier("envois") / secrets.token_hex(12)
    t.write_bytes(b)
    return dict(etag=ranger(u, n["proprietaire_id"], n["parent_id"], n["nom"], t, len(b))["etag"])


# ------------------------------------------------------------------ partages
@route("POST", r"partage/(\d+)")
def partager(h, u, q, x, i):
    n = noeud(u, i, 3)
    if x.get("retirer"):
        executer("DELETE FROM partage WHERE id=? AND noeud_id=?", int(x["retirer"]), n["id"])
        noter(u, n, "a retiré un partage")
        journal(u, "partage retiré", "fichier", n["id"], n["nom"])
        return dict(ok=True)
    t = x.get("type")
    d = {}
    if t != "lien" or "droits" in x:
        d["droits"] = x.get("droits") if x.get("droits") in (("lecture", "ecriture", "depot") if t == "lien" else ("lecture", "ecriture")) else "lecture"
    if t == "lien":
        if not param("liens_actifs"):
            raise Erreur("Les liens publics sont désactivés par l'administrateur.", 403)
        if d.get("droits") in ("ecriture", "depot") and not n["dossier"]:
            raise Erreur("Le dépôt n'est possible que dans un dossier.")
        a = un("SELECT * FROM partage WHERE id=? AND noeud_id=? AND type='lien'", int(x.get("id") or 0), n["id"])
        if x.get("mdp"):
            if len(str(x["mdp"])) < 6:
                raise Erreur("Mot de passe du lien : 6 caractères au minimum.")
            d["mdp_hash"] = core.hacher(str(x["mdp"])[:200])
        elif x.get("sans_mdp"):
            d["mdp_hash"] = None
        if "expire" in x:
            d["expire"] = str(x["expire"])[:10] or None if x["expire"] else None
        if param("liens_mdp") and not (d.get("mdp_hash") or a and a["mdp_hash"] and not x.get("sans_mdp")):
            raise Erreur("Un mot de passe est obligatoire pour les liens publics.")
        if param("liens_jours_max"):
            lim = (dt.date.today() + dt.timedelta(int(param("liens_jours_max")))).isoformat()
            e = d["expire"] if "expire" in d else a and a["expire"]
            d["expire"] = min(e or lim, lim)
        if a:
            modifier("partage", a["id"], d)
            return dict(id=a["id"], jeton=a["jeton"])
        j = secrets.token_urlsafe(16)
        k = inserer("partage", dict(d, noeud_id=n["id"], type="lien", jeton=j, cree=maintenant(), auteur_id=u["id"]))
        noter(u, n, "a créé un lien public")
        journal(u, "lien public créé", "fichier", n["id"], n["nom"])
        return dict(id=k, jeton=j)
    uid, gid = int(x.get("utilisateur_id") or 0) or None, int(x.get("groupe_id") or 0) or None
    if bool(uid) == bool(gid) or not (val("SELECT 1 FROM utilisateur WHERE id=? AND actif=1", uid) if uid else val("SELECT 1 FROM groupe WHERE id=?", gid)):
        raise Erreur("Choisissez une personne ou un groupe.")
    if uid == u["id"]:
        raise Erreur("Cet élément est déjà à vous.")
    executer("DELETE FROM partage WHERE noeud_id=? AND utilisateur_id IS ? AND groupe_id IS ? AND type<>'lien'", n["id"], uid, gid)
    k = inserer("partage", dict(d, noeud_id=n["id"], type="utilisateur" if uid else "groupe", utilisateur_id=uid, groupe_id=gid, cree=maintenant(), auteur_id=u["id"]))
    for c in [uid] if uid else [m["utilisateur_id"] for m in tous("SELECT utilisateur_id FROM membre WHERE groupe_id=? AND utilisateur_id<>?", gid, u["id"])]:
        notifier(c, "%s partage « %s » avec vous" % (nom_de(u), n["nom"]), ("fichiers/%d" if n["dossier"] else "fichier/%d") % n["id"], "Partage : " + n["nom"])
    noter(u, n, "a partagé avec " + (nom_ref("utilisateur", uid) or nom_ref("groupe", gid)))
    journal(u, "partage", "fichier", n["id"], "%s → %s" % (n["nom"], nom_ref("utilisateur", uid) or nom_ref("groupe", gid)))
    return dict(id=k)


# --- liens publics
def _cle():
    f = core.DATA / "cle-liens"
    if not f.exists():
        fd = os.open(str(f), os.O_CREAT | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as s:
            s.write(secrets.token_bytes(32))
    return f.read_bytes()


def _passe(p, exp):
    return "%d.%s" % (exp, hmac.new(_cle(), ("%s|%s|%d" % (p["jeton"], p["mdp_hash"], exp)).encode(), hashlib.sha256).hexdigest())


def lien(j, q, sans_mdp=False):
    p = un("SELECT * FROM partage WHERE jeton=? AND type='lien'", j)
    n = un("SELECT * FROM noeud WHERE id=?", p["noeud_id"]) if p else None
    if not n or not param("liens_actifs") or (p["expire"] and p["expire"] < dt.date.today().isoformat()) or any(a["corbeille"] for a in ancetres(n)) or not val("SELECT actif FROM utilisateur WHERE id=?", n["proprietaire_id"]):
        raise Erreur("Ce lien n'existe pas ou n'est plus valable.", 404)
    if p["mdp_hash"] and not sans_mdp:
        a = q.get("a") or ""
        e = int(a.split(".")[0]) if re.match(r"\d+\.", a) else 0
        if e < time.time() or not hmac.compare_digest(a, _passe(p, e)):
            raise Erreur("Mot de passe nécessaire.", 401)
    return p, n


def _dans(n, racine):
    if not n or n["corbeille"] or not any(a["id"] == racine["id"] for a in ancetres(n)) or any(a["corbeille"] for a in ancetres(n)):
        raise Erreur("Fichier introuvable.", 404)
    return n


@route("GET", r"lien/([\w-]+)", public=True)
def lien_voir(h, u, q, x, j):
    p, n = lien(j, q, True)
    r = dict(nom=n["nom"], dossier=n["dossier"], droits=p["droits"], organisation=param("organisation"), par=nom_ref("utilisateur", n["proprietaire_id"]), expire=p["expire"])
    try:
        lien(j, q)
    except Erreur:
        return dict(mdp=True, organisation=param("organisation"))
    executer("UPDATE partage SET vues=vues+1 WHERE id=?", p["id"])
    if p["droits"] == "depot":
        return r
    c = _dans(un("SELECT * FROM noeud WHERE id=?", int(q["dans"])), n) if q.get("dans") else n
    r["fichiers"] = [fiche(z) for z in (_tri(tous("SELECT * FROM noeud WHERE parent_id=? AND corbeille IS NULL", c["id"])) if c["dossier"] else [c])]
    a = [z["id"] for z in ancetres(c)]
    r["chemin"] = [dict(id=z["id"], nom=z["nom"]) for z in ancetres(c)[:a.index(n["id"]) + 1][::-1]]
    return r


@route("POST", r"lien/([\w-]+)", public=True)
def lien_mdp(h, u, q, x, j):
    cles = [("lien:" + h.ip, 20)]
    if server._bloque(cles):
        raise Erreur("Trop d'essais. Réessayez dans 15 minutes.", 429)
    p, _ = lien(j, q, True)
    if not p["mdp_hash"] or not core.verifier_mdp(str(x.get("mdp") or ""), p["mdp_hash"]):
        server._echec(cles)
        raise Erreur("Mot de passe incorrect.", 403)
    return dict(a=_passe(p, int(time.time()) + 6 * 3600))


@route("GET", r"lien/([\w-]+)/(\d+)", public=True, flux=True)
def lien_contenu(h, u, q, x, j, i):
    p, n = lien(j, q)
    if p["droits"] == "depot":
        raise Erreur("Ce lien sert seulement à déposer des fichiers.", 403)
    f = _dans(un("SELECT * FROM noeud WHERE id=?", int(i)), n)
    h.close_connection = False
    return zipper(h, [f], f["nom"]) if f["dossier"] else servir(h, f, q)


@route("GET", r"lien/([\w-]+)/miniature/(\d+)", public=True)
def lien_miniature(h, u, q, x, j, i):
    p, n = lien(j, q)
    if p["droits"] == "depot":
        raise Erreur("Refusé.", 403)
    return vignette(_dans(un("SELECT * FROM noeud WHERE id=?", int(i)), n))


@route("POST", r"lien/([\w-]+)/envoi", public=True)
def lien_envoi(h, u, q, x, j):
    p, n = lien(j, q)
    if p["droits"] not in ("depot", "ecriture"):
        raise Erreur("Ce lien ne permet pas de déposer.", 403)
    c = _dans(un("SELECT * FROM noeud WHERE id=?", int(x["dans"])), n) if x.get("dans") and p["droits"] == "ecriture" else n
    if val("SELECT count(*) FROM envoi WHERE lien_id=?", p["id"]) > 50:
        raise Erreur("Trop d'envois en cours sur ce lien. Réessayez plus tard.", 429)
    return commencer_envoi(None, p["id"], n["proprietaire_id"], c["id"], x)


@route("PUT", r"lien/([\w-]+)/envoi/([\w-]+)", public=True, flux=True)
def lien_envoi_suite(h, u, q, x, j, e):
    p, _ = lien(j, q)
    v = un("SELECT * FROM envoi WHERE jeton=? AND lien_id=?", e, p["id"])
    if not v:
        raise Erreur("Envoi inconnu ou expiré.", 404)
    return recevoir(h, v, q, None, (str(q.get("nom") or "").strip()[:60] or "Invité") + " (lien public)", False)       # un invité ne remplace jamais un fichier


# ------------------------------------------------------------------ mots de passe d'application (WebDAV)
@route("GET", "appmdp")
def appmdp(h, u, q, x):
    return tous("SELECT id,nom,cree,vu FROM app_mdp WHERE utilisateur_id=? ORDER BY id DESC", u["id"])


@route("POST", "appmdp")
def appmdp_creer(h, u, q, x):
    if x.get("supprimer"):
        executer("DELETE FROM app_mdp WHERE id=? AND utilisateur_id=?", int(x["supprimer"]), u["id"])
        return dict(ok=True)
    n = str(x.get("nom") or "").strip()[:80]
    if not n:
        raise Erreur("Donnez un nom, par exemple « PC portable ».")
    m = "-".join("".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(5)) for _ in range(5))
    inserer("app_mdp", dict(utilisateur_id=u["id"], nom=n, empreinte=core.empreinte(m), cree=maintenant()))
    journal(u, "mot de passe d'application créé", "utilisateur", u["id"], n)
    return dict(mdp=m)


# ------------------------------------------------------------------ recherche et ménage
def chercher(u, t):
    r, ou, a = [], VU, []
    for m in t.split()[:6]:
        ou += " AND (sansaccent(n.nom) LIKE ? OR n.id IN (SELECT noeud_id FROM etiquette WHERE sansaccent(nom) LIKE ?))"
        a += ["%" + sans_accent(m) + "%"] * 2
    for n in tous("SELECT n.* FROM noeud n WHERE %s ORDER BY n.proprietaire_id<>%d, n.modifie DESC LIMIT 3000" % (ou, u["id"]), *a):
        if len(r) >= 60:
            break
        z = ancetres(n)
        if not any(k["corbeille"] for k in z) and droit(u, n):
            r.append(dict(url=("fichiers/%d" if n["dossier"] else "fichier/%d") % n["id"], nom=n["nom"], type="Dossier" if n["dossier"] else "Fichier", plus="/".join(k["nom"] for k in z[:0:-1] if droit(u, k))))
    return r


S.RECHERCHES.append(chercher)
S.MOI.append(lambda u: dict(quota=quota(u["id"]), utilise=utilise(u["id"]), liens=bool(param("liens_actifs")), liens_mdp=bool(param("liens_mdp")), dav=bool(param("dav_actif"))))


def menage():
    j = lambda n: ecrire_date(dt.datetime.now() - dt.timedelta(days=int(n)))
    k = 0
    if param("corbeille_jours"):
        for n in tous("SELECT * FROM noeud WHERE corbeille<?", j(param("corbeille_jours"))):
            if un("SELECT 1 z FROM noeud WHERE id=?", n["id"]):
                k += effacer(n)
    v = []
    if param("versions_jours"):
        v += tous("SELECT id,blob FROM version WHERE date<?", j(param("versions_jours")))
    if param("versions_max"):
        v += tous("SELECT id,blob FROM (SELECT id,blob,row_number() OVER (PARTITION BY noeud_id ORDER BY id DESC) r FROM version) WHERE r>?", int(param("versions_max")))
    for z in v:
        executer("DELETE FROM version WHERE id=?", z["id"])
    jeter({z["blob"] for z in v})
    for e in tous("SELECT * FROM envoi WHERE date<?", time.time() - 86400):
        (dossier("envois") / e["jeton"]).unlink(missing_ok=True)
        executer("DELETE FROM envoi WHERE jeton=?", e["jeton"])
    executer("DELETE FROM activite WHERE date<?", j(365))
    return "%d élément(s) de corbeille et %d version(s) effacés" % (k, len(v))


S.TACHES.append(("Corbeille et anciennes versions", 3600, menage))


def verifier():
    """Compare la base et le disque (diagnostic)."""
    b = {r["blob"] for r in tous("SELECT blob FROM noeud WHERE blob IS NOT NULL UNION SELECT blob FROM version")}
    d = {f.name for p in dossier("fichiers").iterdir() if p.is_dir() for f in p.iterdir()}
    return len(b - d), len(d - b)


_ = (json, lire_date)
