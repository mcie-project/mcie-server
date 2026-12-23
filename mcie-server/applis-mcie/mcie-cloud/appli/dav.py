# -*- coding: utf-8 -*-
"""MCIE Cloud : dossier réseau WebDAV (RFC 4918, classes 1 et 2) à l'adresse /dav/.
Connexion avec l'identifiant et un mot de passe d'application. Les partages reçus sont dans « Partagés avec moi »."""
import base64
import os
import re
import secrets
import time
import urllib.parse
import xml.etree.ElementTree as ET
from email.utils import formatdate
from xml.sax.saxutils import escape

import appli
from mcsocle import core, server
from mcsocle import registre as S
from mcsocle.core import Erreur, executer, lire_date, maintenant, param, tous, un

from . import fichiers as F

RECUS = "Partagés avec moi"
VERROUS = {}                     # id du nœud ou (parent, nom) -> (jeton, utilisateur, fin)


def identifier(h):
    a = h.headers.get("Authorization") or ""
    if not a.startswith("Basic "):
        return None
    try:
        l, _, m = base64.b64decode(a[6:]).decode("utf-8").partition(":")
    except ValueError:
        return None
    cles = [("dav:" + h.ip, 30)]
    if server._bloque(cles):
        raise Erreur("Trop d'essais", 429)
    p = un("SELECT a.*,u.id uid FROM app_mdp a JOIN utilisateur u ON u.id=a.utilisateur_id WHERE a.empreinte=? AND u.actif=1 AND (u.login=? COLLATE NOCASE OR u.mail=? COLLATE NOCASE)", core.empreinte(m.strip()), l, l)
    if not p:
        server._echec(cles)
        return None
    if (p["vu"] or "")[:16] != maintenant()[:16]:
        executer("UPDATE app_mdp SET vu=? WHERE id=?", maintenant(), p["id"])
    u = un("SELECT * FROM utilisateur WHERE id=?", p["uid"])
    u["_ip"] = h.ip
    return u


class Lieu:
    """Où mène un chemin : racine, dossier des partages reçus, nœud, ou emplacement libre (parent connu)."""

    def __init__(self, genre, n=None, parent=None, nom="", prop=None):
        self.genre, self.n, self.parent, self.nom, self.prop = genre, n, parent, nom, prop


def resoudre(u, ch):
    m = [F.unicodedata.normalize("NFC", x) for x in ch.split("/") if x]
    if not m:
        return Lieu("racine")
    if any(x in (".", "..") for x in m):
        raise Erreur("Chemin invalide", 400)
    if m[0] == RECUS:
        if len(m) == 1:
            return Lieu("recus")
        n = next((x for x in F.recus(u) if x["nom"].lower() == m[1].lower() and F.droit(u, x)), None)
        if not n:
            raise Erreur("Introuvable", 404)
        r = m[2:]
    else:
        n, r = None, m
    for k, x in enumerate(r):
        prop = n["proprietaire_id"] if n else u["id"]
        if n and not n["dossier"]:
            raise Erreur("Introuvable", 404)
        z = F.existe(prop, n["id"] if n else None, x)
        if not z:
            if k == len(r) - 1:
                return Lieu("libre", parent=n, nom=x, prop=prop)
            raise Erreur("Le dossier parent n'existe pas", 409)
        n = z
    return Lieu("noeud", n, F.un("SELECT * FROM noeud WHERE id=?", n["parent_id"]) if n["parent_id"] else None, n["nom"], n["proprietaire_id"])


def exiger_ecriture(u, l):
    c = l.n or l.parent
    if l.genre in ("racine", "recus") or c and F.droit(u, c) < 2:
        raise Erreur("Lecture seule", 403)


def _cle(l):
    return l.n["id"] if l.n else (l.parent["id"] if l.parent else -(l.prop or 0), l.nom.lower())


def verrou(h, u, l):
    v = VERROUS.get(_cle(l))
    if v and v[2] > time.time() and v[0] not in (h.headers.get("If") or "") + (h.headers.get("Lock-Token") or ""):
        raise Erreur("Fichier ouvert par une autre personne", 423)


def _prop(url, n, nom=None):
    """Réponse PROPFIND d'un nœud, ou d'un dossier virtuel si n est vide."""
    d = not n or n["dossier"]
    t = lambda s: formatdate(lire_date(s).timestamp(), usegmt=True)
    p = "<D:displayname>%s</D:displayname><D:resourcetype>%s</D:resourcetype>" % (escape(nom or n["nom"]), "<D:collection/>" if d else "")
    if n:
        p += "<D:getlastmodified>%s</D:getlastmodified><D:creationdate>%s</D:creationdate><D:getetag>\"%s\"</D:getetag>" % (t(n["modifie"]), lire_date(n["cree"]).astimezone(core.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), n["etag"])
    if not d:
        p += "<D:getcontentlength>%d</D:getcontentlength><D:getcontenttype>%s</D:getcontenttype>" % (n["taille"], escape(n["mime"] or "application/octet-stream"))
    p += "<D:supportedlock><D:lockentry><D:lockscope><D:exclusive/></D:lockscope><D:locktype><D:write/></D:locktype></D:lockentry></D:supportedlock>"
    return "<D:response><D:href>%s</D:href><D:propstat><D:prop>%s</D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>" % (escape(urllib.parse.quote(url + ("/" if d and not url.endswith("/") else ""))), p)


def traiter(h, m, q):
    try:
        return _traiter(h, m, q)
    except Erreur as e:
        h.close_connection = True                      # le corps de la requête n'a peut-être pas été lu
        code = {400: 400, 401: 401}.get(e.code, e.code)
        return h.envoyer(code, str(e).encode(), "text/plain; charset=utf-8")


def _traiter(h, m, q):
    c, ch = h.command, m.group(1) or "/"
    if not param("dav_actif"):
        raise Erreur("Le dossier réseau est désactivé.", 403)
    if c == "OPTIONS":
        return h.envoyer(200, b"", "text/plain", (("DAV", "1, 2"), ("MS-Author-Via", "DAV"), ("Allow", "OPTIONS, GET, HEAD, PUT, DELETE, MKCOL, COPY, MOVE, PROPFIND, PROPPATCH, LOCK, UNLOCK")))
    u = identifier(h)
    if not u:
        h.close_connection = True
        return h.envoyer(401, "Identifiant et mot de passe d'application nécessaires.".encode(), "text/plain; charset=utf-8", (("WWW-Authenticate", 'Basic realm="%s", charset="UTF-8"' % appli.PRODUIT),))
    try:
        l = resoudre(u, ch)
    except Erreur as e:
        if e.code == 409 and c in ("GET", "HEAD", "PROPFIND", "DELETE"):
            raise Erreur("Introuvable", 404)
        raise
    if l.genre == "libre" and c not in ("PUT", "MKCOL", "LOCK"):
        raise Erreur("Introuvable", 404)
    if c in ("GET", "HEAD"):
        if not l.n or l.n["dossier"]:
            return h.envoyer(200, "Ouvrez cette adresse comme dossier réseau.".encode(), "text/plain; charset=utf-8")
        return h.envoyer_fichier(F.chemin(l.n["blob"]), "application/octet-stream", l.n["nom"], False, (("ETag", '"%s"' % l.n["etag"]), ("Last-Modified", formatdate(lire_date(l.n["modifie"]).timestamp(), usegmt=True))))
    if c == "PUT":
        return deposer(h, u, l)
    corps = h.corps_recu(1048576)
    if c == "PROPFIND":
        b = "/dav" + ("/" + ch.strip("/") if ch.strip("/") else "")
        r = [_prop(b, l.n, "MCIE Cloud" if l.genre == "racine" else RECUS if l.genre == "recus" else None)]
        if h.headers.get("Depth", "1") != "0" and (not l.n or l.n["dossier"]):
            if l.genre == "racine":
                e = tous("SELECT * FROM noeud WHERE parent_id IS NULL AND proprietaire_id=? AND corbeille IS NULL", u["id"])
                r.append(_prop(b + "/" + RECUS, None, RECUS))
            elif l.genre == "recus":
                e = [x for x in F.recus(u) if F.droit(u, x)]
            else:
                e = tous("SELECT * FROM noeud WHERE parent_id=? AND corbeille IS NULL", l.n["id"])
            r += [_prop(b + "/" + x["nom"], x) for x in e]
        return xml(h, 207, '<D:multistatus xmlns:D="DAV:">%s</D:multistatus>' % "".join(r))
    if c == "PROPPATCH":                                # Windows veut dater les fichiers : accepté sans effet
        noms = re.findall(r"\{([^}]*)\}([^\s]+)", " ".join(x.tag for p in _lire_xml(corps).iter("{DAV:}prop") for x in p))
        return xml(h, 207, '<D:multistatus xmlns:D="DAV:"><D:response><D:href>%s</D:href><D:propstat><D:prop>%s</D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response></D:multistatus>' % (
            escape(urllib.parse.quote("/dav" + ch)), "".join('<x%d:%s xmlns:x%d="%s"/>' % (i, escape(n), i, escape(e, {'"': "&quot;"})) for i, (e, n) in enumerate(noms))))
    if c == "MKCOL":
        if corps:
            raise Erreur("Corps inattendu", 415)
        if l.genre != "libre":
            raise Erreur("Existe déjà", 405)
        exiger_ecriture(u, l)
        F.creer_dossier(u, l.prop, l.parent["id"] if l.parent else None, l.nom)
        return h.envoyer(201, b"", "text/plain")
    if c == "LOCK":
        return verrouiller(h, u, l, corps)
    if c == "UNLOCK":
        v = VERROUS.get(_cle(l))
        if v and v[0] in (h.headers.get("Lock-Token") or ""):
            del VERROUS[_cle(l)]
        return h.envoyer(204, b"", "text/plain")
    if c in ("DELETE", "MOVE", "COPY"):
        if not l.n:
            raise Erreur("Dossier virtuel", 403)
        if c != "COPY":
            exiger_ecriture(u, l)
            if F.droit(u, l.n) < 3 and any(x["id"] == l.n["id"] for x in F.recus(u)):
                raise Erreur("Seul le propriétaire peut déplacer ou supprimer ce partage", 403)
            verrou(h, u, l)
        if c == "DELETE":
            F.a_la_corbeille(u, l.n)
            VERROUS.pop(_cle(l), None)
            return h.envoyer(204, b"", "text/plain")
        d = urllib.parse.urlsplit(h.headers.get("Destination") or "")
        if d.netloc and d.netloc != h.headers.get("Host"):
            raise Erreur("Autre serveur", 502)
        p = urllib.parse.unquote(d.path)
        if not p.startswith("/dav/"):
            raise Erreur("Destination invalide", 400)
        v = resoudre(u, p[4:])
        exiger_ecriture(u, v)
        if v.genre == "noeud" and v.n["id"] != l.n["id"] and h.headers.get("Overwrite", "T").upper() == "F":
            raise Erreur("Existe déjà", 412)
        verrou(h, u, v)
        nom = [x for x in p.split("/") if x][-1]
        (F.deplacer if c == "MOVE" else F.copier)(u, l.n, v.parent, nom, True)
        VERROUS.pop(_cle(l), None)
        return h.envoyer(204 if v.genre == "noeud" else 201, b"", "text/plain")
    raise Erreur("Méthode refusée", 405)


def _lire_xml(corps):
    if b"<!DOCTYPE" in corps.upper() or b"<!ENTITY" in corps.upper():
        raise Erreur("XML refusé", 400)
    try:
        return ET.fromstring(corps) if corps.strip() else ET.Element("vide")
    except ET.ParseError:
        raise Erreur("XML illisible", 400)


def xml(h, code, t, plus=()):
    return h.envoyer(code, ('<?xml version="1.0" encoding="utf-8"?>\n' + t).encode(), "application/xml; charset=utf-8", plus)


def deposer(h, u, l):
    if l.genre in ("racine", "recus") or l.n and l.n["dossier"]:
        raise Erreur("Ce n'est pas un fichier", 405)
    exiger_ecriture(u, l)
    verrou(h, u, l)
    maxi = int(param("fichier_max_go")) * 1073741824
    chunk = "chunked" in (h.headers.get("Transfer-Encoding") or "").lower()
    n = int(h.headers.get("Content-Length") or 0)
    if n < 0 or n > maxi:
        raise Erreur("Trop gros", 413)
    F.place(l.prop, n)
    t = F.dossier("envois") / secrets.token_hex(12)
    try:
        total = 0
        with open(t, "wb") as f:
            for b in _morceaux(h) if chunk else _fixe(h, n):
                total += len(b)
                if total > maxi:
                    raise Erreur("Trop gros", 413)
                f.write(b)
        F.ranger(u, l.prop, l.parent["id"] if l.parent else None, l.nom, t, total)
    finally:
        if t.exists():
            os.unlink(t)
    return h.envoyer(204 if l.n else 201, b"", "text/plain")


def _fixe(h, n):
    while n:
        b = h.rfile.read(min(262144, n))
        if not b:
            raise Erreur("Interrompu", 400)
        n -= len(b)
        yield b


def _morceaux(h):
    """Corps « chunked », utilisé par macOS."""
    while True:
        l = h.rfile.readline(100).split(b";")[0].strip()
        try:
            n = int(l, 16)
        except ValueError:
            raise Erreur("Envoi illisible", 400)
        if not n:
            while h.rfile.readline(1000).strip():
                pass
            return
        yield from _fixe(h, n)
        h.rfile.readline(10)


def verrouiller(h, u, l, corps):
    if l.genre in ("racine", "recus"):
        raise Erreur("Dossier virtuel", 403)
    exiger_ecriture(u, l)
    verrou(h, u, l)
    neuf = l.genre == "libre"
    if neuf and corps:                                     # verrouiller un nom libre crée un fichier vide (RFC 4918, 7.3)
        t = F.dossier("envois") / secrets.token_hex(12)
        t.write_bytes(b"")
        l = Lieu("noeud", F.ranger(u, l.prop, l.parent["id"] if l.parent else None, l.nom, t, 0), l.parent, l.nom, l.prop)
    for k in [k for k, v in VERROUS.items() if v[2] < time.time()]:
        VERROUS.pop(k, None)
    k = _cle(l)
    j = VERROUS[k][0] if k in VERROUS else "opaquelocktoken:%s-%s-%s-%s-%s" % tuple(secrets.token_hex(n) for n in (4, 2, 2, 2, 6))
    VERROUS[k] = (j, u["id"], time.time() + 600)
    return xml(h, 201 if neuf and corps else 200, '<D:prop xmlns:D="DAV:"><D:lockdiscovery><D:activelock><D:locktype><D:write/></D:locktype><D:lockscope><D:exclusive/></D:lockscope><D:depth>0</D:depth><D:owner>%s</D:owner><D:timeout>Second-600</D:timeout><D:locktoken><D:href>%s</D:href></D:locktoken></D:activelock></D:lockdiscovery></D:prop>' % (escape(u["login"]), j), (("Lock-Token", "<%s>" % j),))


S.CHEMINS.append((re.compile(r"^/dav(/.*)?$"), traiter))


def racine(h, m, q):
    """Windows interroge la racine du site avant d'ouvrir /dav/."""
    if h.command in ("GET", "HEAD"):
        return h.fichier("/")
    if h.command == "OPTIONS":
        return h.envoyer(200, b"", "text/plain", (("DAV", "1, 2"), ("MS-Author-Via", "DAV"), ("Allow", "OPTIONS, GET, HEAD, PROPFIND")))
    h.close_connection = True
    if h.command == "PROPFIND" and param("dav_actif"):
        try:
            u = identifier(h)
        except Erreur:
            u = None
        if u:
            return xml(h, 207, '<D:multistatus xmlns:D="DAV:">%s</D:multistatus>' % (_prop("/", None, appli.PRODUIT) + _prop("/dav", None, "dav")))
        return h.envoyer(401, b"", "text/plain", (("WWW-Authenticate", 'Basic realm="%s", charset="UTF-8"' % appli.PRODUIT),))
    return h.envoyer(405, b"", "text/plain")


S.CHEMINS.append((re.compile(r"^/$"), racine))
