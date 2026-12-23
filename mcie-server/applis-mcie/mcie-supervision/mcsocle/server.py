# -*- coding: utf-8 -*-
"""Socle MCIE : serveur web (HTTPS) et API commune."""
import json
import os
import re
import secrets
import socket
import ssl
import sys
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import appli

from . import annuaire, core, courriel, documents, objets, planifie
from . import registre as S
from .core import Erreur, executer, inserer, journal, maintenant, modifier, nom_de, param, tous, un, val

ROUTES = []
ECHECS, VERROU = {}, threading.Lock()
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg"}
CORPS_MAX = 80 * 1048576
COOKIE = appli.SLUG.replace("-", "_")


def route(methode, motif, public=False, flux=False):
    """flux : la fonction lit elle-même le corps de la requête (gros fichiers) ; x vaut alors None."""
    def f(g):
        ROUTES.append((methode, re.compile("^/api/" + motif + "$"), g, public, flux))
        return g
    return f


class Brut:
    """Réponse autre que JSON (fichier)."""

    def __init__(self, corps, typ, nom=None, inline=False):
        self.corps, self.type, self.nom, self.inline = corps, typ, nom, inline


# ------------------------------------------------------------------ connexion
def _bloque(cles):
    t = time.time()
    with VERROU:
        for k in list(ECHECS):
            if t - ECHECS[k][1] > 900:
                del ECHECS[k]
        return any(ECHECS.get(k, (0, 0))[0] >= n for k, n in cles)


def _echec(cles):
    with VERROU:
        for k, _ in cles:
            ECHECS[k] = (ECHECS.get(k, (0, 0))[0] + 1, time.time())


@route("GET", "accueil", public=True)
def accueil(h, u, q, x):
    p = param()
    return dict(produit=appli.PRODUIT, version=appli.VERSION, organisation=p["organisation"], accueil=p["accueil"], annuaire=bool(p["ldap_actif"]))


@route("POST", "connexion", public=True)
def connexion(h, u, q, x):
    login, mdp = str(x.get("login") or "").strip()[:200], str(x.get("mdp") or "")[:1000]
    if not login or not mdp:
        raise Erreur("Saisissez votre identifiant et votre mot de passe.")
    cles = [("ip:" + h.ip, 30), ("c:" + login.lower(), 8)]
    if _bloque(cles):
        raise Erreur("Trop d'essais. Réessayez dans 15 minutes.", 429)
    c = un("SELECT * FROM utilisateur WHERE (login=? COLLATE NOCASE) AND actif=1", login)
    if not c:
        m = tous("SELECT * FROM utilisateur WHERE mail=? COLLATE NOCASE AND actif=1", login)
        c = m[0] if len(m) == 1 else None
    ok = None
    if c and c["source"] != "annuaire":
        ok = c if core.verifier_mdp(mdp, c["mdp_hash"]) else None
    else:
        try:
            ok = annuaire.authentifier(login, mdp)
        except Erreur as e:
            print("Annuaire : %s" % e, file=sys.stderr, flush=True)
            raise Erreur("L'annuaire de l'organisation ne répond pas. Réessayez, ou prévenez l'administrateur.", 503)
        if not ok and not param("ldap_actif"):
            core.verifier_mdp(mdp, None)
    if not ok:
        _echec(cles)
        journal(None, "échec de connexion", "utilisateur", None, login, h.ip)
        raise Erreur("Identifiant ou mot de passe incorrect.", 401)
    if ok["totp_actif"]:
        if not x.get("code"):
            return dict(code=True)
        if not core.totp_ok(ok["totp"], x["code"]):
            _echec(cles)
            raise Erreur("Code à 6 chiffres incorrect.", 401)
    with VERROU:
        ECHECS.pop(cles[1][0], None)
    j = core.ouvrir_session(ok["id"], h.ip, h.headers.get("User-Agent"))
    h.cookies.append("%s=%s; Path=/; HttpOnly; SameSite=Lax%s" % (COOKIE, j, "; Secure" if h.server.https else ""))
    journal(dict(ok, _ip=h.ip), "connexion", "utilisateur", ok["id"])
    return dict(ok=True)


@route("POST", "deconnexion")
def deconnexion(h, u, q, x):
    executer("DELETE FROM session WHERE jeton=?", u.get("_session") or "")
    h.cookies.append(COOKIE + "=; Path=/; Max-Age=0; HttpOnly")
    return dict(ok=True)


def _objets_pour(u):
    r = {}
    for k, o in S.OBJETS.items():
        if objets.peut(u, o):
            r[k] = dict(cle=k, lib=o["lib"], libs=o["libs"], champs=o["champs"], ecrire=objets.peut(u, o, True), docs=bool(o.get("docs")),
                        tri=o["tri"], titre=o["titre"])
    return r


@route("GET", "moi")
def moi(h, u, q, x):
    p = param()
    r = dict(id=u["id"], login=u["login"], nom=nom_de(u), mail=u["mail"], profil=u["profil"], profil_lib=S.PROFILS[u["profil"]], csrf=u["_csrf"], source=u["source"], totp=bool(u["totp_actif"]),
             doit_changer=bool(u["doit_changer"]) and u["source"] != "annuaire", admin=u["profil"] == "admin", prefs=json.loads(u["prefs"] or "{}"), version=appli.VERSION, produit=appli.PRODUIT,
             organisation=p["organisation"], accueil=p["accueil"], objets=_objets_pour(u), profils=S.PROFILS, compteurs=compter(u))
    for f in S.MOI:
        r.update(f(u))
    return r


def compter(u):
    return dict(notifs=val("SELECT count(*) FROM notif WHERE utilisateur_id=? AND lu=0", u["id"]))


@route("POST", "moi")
def moi_maj(h, u, q, x):
    a = x.get("action")
    if a == "mdp":
        if u["source"] == "annuaire":
            raise Erreur("Votre mot de passe est géré par l'annuaire de l'organisation.")
        if not core.verifier_mdp(str(x.get("ancien") or ""), u["mdp_hash"]):
            raise Erreur("Mot de passe actuel incorrect.")
        n = str(x.get("nouveau") or "")
        if core.verifier_mdp(n, u["mdp_hash"]):
            raise Erreur("Choisissez un mot de passe différent de l'actuel.")
        core.controler_mdp(n, u["login"])
        modifier("utilisateur", u["id"], dict(mdp_hash=core.hacher(n), doit_changer=0))
        executer("DELETE FROM session WHERE utilisateur_id=? AND jeton<>?", u["id"], u["_session"])
        journal(u, "mot de passe changé", "utilisateur", u["id"])
    elif a == "2fa_debut":
        if u["totp_actif"]:
            raise Erreur("La double authentification est déjà active.")
        import base64
        s = base64.b32encode(secrets.token_bytes(20)).decode()
        modifier("utilisateur", u["id"], dict(totp=s))
        return dict(secret=s, uri="otpauth://totp/%s:%s?secret=%s&issuer=%s" % (urllib.parse.quote(appli.PRODUIT), urllib.parse.quote(u["login"]), s, urllib.parse.quote(appli.PRODUIT)))
    elif a == "2fa_fin":
        if not u["totp"] or not core.totp_ok(u["totp"], x.get("code")):
            raise Erreur("Code incorrect. Vérifiez l'heure du téléphone et du serveur.")
        modifier("utilisateur", u["id"], dict(totp_actif=1))
        journal(u, "double authentification activée", "utilisateur", u["id"])
    elif a == "2fa_arret":
        if not core.totp_ok(u["totp"] or "", x.get("code")):
            raise Erreur("Code incorrect.")
        modifier("utilisateur", u["id"], dict(totp=None, totp_actif=0))
        journal(u, "double authentification désactivée", "utilisateur", u["id"])
    elif a == "prefs":
        p = x.get("prefs")
        if not isinstance(p, dict) or len(json.dumps(p)) > 20000:
            raise Erreur("Préférences invalides.")
        modifier("utilisateur", u["id"], dict(prefs=json.dumps(p)))
    else:
        raise Erreur("Action inconnue.")
    return dict(ok=True)


# ------------------------------------------------------------------ objets
@route("GET", r"o/(\w+)")
def o_liste(h, u, q, x, cle):
    return objets.lister(u, cle, q)


@route("GET", r"o/(\w+)/csv")
def o_csv(h, u, q, x, cle):
    return Brut(objets.exporter(u, cle, q).encode("utf-8"), "text/csv; charset=utf-8", "%s-%s-%s.csv" % (appli.SLUG, cle, time.strftime("%Y%m%d")))


@route("POST", r"o/(\w+)/import")
def o_import(h, u, q, x, cle):
    return objets.importer(u, cle, str(x.get("texte") or ""), bool(x.get("simuler", True)))


@route("GET", r"choix/(\w+)")
def o_choix(h, u, q, x, cle):
    return objets.choix(u, cle, q)


@route("POST", r"o/(\w+)")
def o_creer(h, u, q, x, cle):
    return dict(id=objets.enregistrer(u, cle, x))


@route("GET", r"o/(\w+)/(\d+)")
def o_lire(h, u, q, x, cle, i):
    i = int(i)
    d = objets.lire(u, cle, i)
    o = S.OBJETS[cle]
    s = S.DETAILS[cle](u, i, d) if cle in S.DETAILS else {}
    if cle == "groupe":
        s["membres"] = tous("SELECT u.id,u.login,u.nom,u.prenom,u.profil FROM membre m JOIN utilisateur u ON u.id=m.utilisateur_id WHERE m.groupe_id=? ORDER BY sansaccent(u.nom)", i)
    elif cle == "utilisateur":
        s["groupes"] = tous("SELECT g.id,g.nom FROM membre m JOIN groupe g ON g.id=m.groupe_id WHERE m.utilisateur_id=?", i)
        s["totp"] = bool(val("SELECT totp_actif FROM utilisateur WHERE id=?", i))
    if o.get("docs"):
        s["documents"] = documents.liste(u, cle, i)
    if o.get("journal"):
        s["historique"] = tous("SELECT date,auteur,action,detail FROM journal WHERE objet=? AND objet_id=? ORDER BY id DESC LIMIT 100", cle, i)
    d["_plus"] = s
    return d


@route("PUT", r"o/(\w+)/(\d+)")
def o_maj(h, u, q, x, cle, i):
    return dict(id=objets.enregistrer(u, cle, x, int(i)))


@route("DELETE", r"o/(\w+)/(\d+)")
def o_suppr(h, u, q, x, cle, i):
    return dict(message=objets.supprimer(u, cle, int(i)))


@route("POST", r"groupe/(\d+)/membre")
def g_membre(h, u, q, x, i):
    i = int(i)
    objets.exiger(u, S.OBJETS["groupe"], True)
    objets.lire(u, "groupe", i)
    m = objets._convertir(dict(type="ref", vers="utilisateur", lib="Utilisateur"), x.get("utilisateur_id"))
    executer("DELETE FROM membre WHERE groupe_id=? AND utilisateur_id=?" if x.get("retirer") else "INSERT OR IGNORE INTO membre VALUES(?,?)", i, m)
    journal(u, "membre retiré" if x.get("retirer") else "membre ajouté", "groupe", i, objets.nom_ref("utilisateur", m))
    return dict(ok=True)


@route("POST", r"utilisateur/(\d+)/sans2fa")
def u_sans2fa(h, u, q, x, i):
    admin(u)
    modifier("utilisateur", int(i), dict(totp=None, totp_actif=0))
    journal(u, "double authentification retirée", "utilisateur", int(i))
    return dict(ok=True)


@route("GET", "recherche")
def recherche(h, u, q, x):
    t = (q.get("q") or "").strip()
    return [r for f in S.RECHERCHES for r in f(u, t)] if t else []


@route("GET", "compteurs")
def compteurs(h, u, q, x):
    return compter(u)


@route("GET", "notifs")
def notifs(h, u, q, x):
    return tous("SELECT * FROM notif WHERE utilisateur_id=? ORDER BY id DESC LIMIT 40", u["id"])


@route("POST", "notifs")
def notifs_lues(h, u, q, x):
    executer("UPDATE notif SET lu=1 WHERE utilisateur_id=?", u["id"])
    return dict(ok=True)


# ------------------------------------------------------------------ documents
@route("POST", "document")
def doc_ajouter(h, u, q, x):
    return dict(id=documents.ajouter(u, q.get("objet") or "", int(q.get("id") or 0), q.get("nom"), x))


@route("GET", r"document/(\d+)")
def doc_lire(h, u, q, x, i):
    d, c, affichable = documents.ouvrir(u, int(i))
    return Brut(c, d["mime"] if affichable else "application/octet-stream", d["nom"], affichable and q.get("voir") == "1")


@route("DELETE", r"document/(\d+)")
def doc_suppr(h, u, q, x, i):
    documents.supprimer(u, int(i))
    return dict(ok=True)


# ------------------------------------------------------------------ administration
def admin(u):
    if u["profil"] != "admin":
        raise Erreur("Réservé aux administrateurs.", 403)


@route("GET", "param")
def p_lire(h, u, q, x):
    admin(u)
    p = param()
    for k in S.SECRETS:
        p[k] = "••••••••" if p[k] else ""
    return p


@route("PUT", "param")
def p_ecrire(h, u, q, x):
    admin(u)
    x = {k: v for k, v in x.items() if k in S.PARAMS and not (k in S.SECRETS and v == "••••••••")}
    if x.get("url") and not re.match(r"^https?://[^\s\"<>]+$", x["url"]):
        raise Erreur("L'adresse du portail doit commencer par https://")
    if x.get("ldap_uri") and not re.match(r"^ldaps?://[A-Za-z0-9.:\[\]-]+/?$", x["ldap_uri"]):
        raise Erreur("Adresse d'annuaire invalide. Exemple : ldaps://192.168.0.10:636")
    for k in ("ldap_login", "ldap_nom", "ldap_prenom", "ldap_mail"):
        if k in x and not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", x[k] or ""):
            raise Erreur("Nom d'attribut LDAP invalide : %s" % x[k])
    for k in ("ldap_uri", "smtp_hote"):       # un mot de passe enregistré n'est pas envoyé à un autre serveur
        s = k.split("_")[0] + "_mdp"
        if k in x and x[k] != param(k) and s not in x and param(s):
            x[s] = ""
    core.regler(x)
    journal(u, "réglages modifiés", "param", None, ", ".join(k for k in x if k not in S.SECRETS))
    return p_lire(h, u, q, x)


@route("POST", r"admin/(\w+)")
def a_action(h, u, q, x, a):
    admin(u)
    if a == "smtp":
        courriel.tester(u["mail"])
        return dict(message="Message envoyé à %s." % u["mail"])
    if a == "ldap":
        r = annuaire.chercher(param())
        return dict(message="%d compte(s) trouvé(s). %s" % (len(r), ", ".join(e["login"] for e in r[:15])))
    if a == "ldap_sync":
        r = annuaire.synchroniser(u)
        return dict(message="%(trouves)d compte(s) lus : %(crees)d créé(s), %(modifies)d mis à jour, %(ignores)d compte(s) local(aux) de même nom ignoré(s)." % r + (" Absents de l'annuaire : %s." % ", ".join(r["absents"][:20]) if r["absents"] else ""))
    if a == "ldap_modele":
        return annuaire.MODELES.get(x.get("modele")) or {}
    if a == "sauvegarder":
        n = core.sauvegarder()
        journal(u, "sauvegarde", "param", None, n)
        return dict(message="Sauvegarde créée : %s" % n)
    if a == "jeton":
        n = str(x.get("nom") or "").strip()[:80]
        cible = un("SELECT * FROM utilisateur WHERE id=? AND actif=1", int(x.get("utilisateur_id") or u["id"]))
        if not n or not cible:
            raise Erreur("Donnez un nom au jeton et choisissez le compte utilisé.")
        j = "mcie_" + secrets.token_urlsafe(32)
        inserer("jeton_api", dict(nom=n, empreinte=core.empreinte(j), utilisateur_id=cible["id"], cree=maintenant()))
        journal(u, "jeton d'API créé", "param", None, "%s (%s)" % (n, cible["login"]))
        return dict(jeton=j)
    if a == "jeton_suppr":
        executer("DELETE FROM jeton_api WHERE id=?", int(x.get("id") or 0))
        journal(u, "jeton d'API supprimé", "param")
        return dict(ok=True)
    if a == "renvoyer":
        executer("UPDATE courriel SET etat='attente', essais=0, prochain=0 WHERE etat='erreur'")
        return dict(ok=True)
    raise Erreur("Action inconnue.", 404)


@route("GET", r"admin/(\w+)")
def a_lire(h, u, q, x, a):
    if a == "journal" and u["profil"] == "admin":
        ou, b = "1=1", []
        for m in (q.get("q") or "").split()[:5]:
            ou += " AND sansaccent(coalesce(auteur,'')||' '||coalesce(action,'')||' '||coalesce(detail,'')||' '||coalesce(objet,'')||' '||coalesce(ip,'')) LIKE ?"
            b.append("%" + core.sans_accent(m) + "%")
        p = max(1, int(q.get("page") or 1))
        return dict(total=val("SELECT count(*) FROM journal WHERE " + ou, *b), page=p, taille=50, lignes=tous("SELECT * FROM journal WHERE %s ORDER BY id DESC LIMIT 50 OFFSET ?" % ou, *b, (p - 1) * 50))
    admin(u)
    if a == "etat":
        import shutil
        d = shutil.disk_usage(str(core.DATA))
        return dict(slug=appli.SLUG, version=appli.VERSION, python=sys.version.split()[0], base=os.path.getsize(core.BASE), documents=val("SELECT coalesce(sum(taille),0) FROM document"), disque_libre=d.free, disque_total=d.total, taches=planifie.ETAT, donnees=str(core.DATA),
                    courriels={r["etat"]: r["n"] for r in tous("SELECT etat,count(*) n FROM courriel GROUP BY etat")}, sauvegardes=core.sauvegardes(),
                    nombres={k: val("SELECT count(*) FROM " + t) for k, t in tuple(getattr(appli, "NOMBRES", ())) + (("Utilisateurs", "utilisateur"),)})
    if a == "courriels":
        return tous("SELECT id,date,a,sujet,etat,essais,erreur FROM courriel ORDER BY id DESC LIMIT 200")
    if a == "jetons":
        return tous("SELECT j.id,j.nom,j.cree,j.vu,u.login FROM jeton_api j LEFT JOIN utilisateur u ON u.id=j.utilisateur_id ORDER BY j.id DESC")
    raise Erreur("Page inconnue.", 404)


@route("GET", r"sauvegarde/([\w.-]+)")
def sauv(h, u, q, x, nom):
    admin(u)
    if nom not in [s["nom"] for s in core.sauvegardes()]:
        raise Erreur("Sauvegarde introuvable.", 404)
    journal(u, "sauvegarde téléchargée", "param", None, nom)
    return Brut((core.SAUV / nom).read_bytes(), "application/gzip", nom)


# ------------------------------------------------------------------ HTTP
class Gestion(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "MCIE", ""
    timeout = 60

    def log_message(self, *a):
        pass

    def setup(self):
        super().setup()
        self.cookies = []

    def finish(self):
        try:
            super().finish()
        finally:
            core.fermer()

    def handle(self):
        try:
            super().handle()
        except (ssl.SSLError, ConnectionError, socket.timeout, OSError):
            pass                                    # navigateur parti, ou certificat refusé par le client

    @property
    def ip(self):
        a = self.client_address[0]
        a = a[7:] if a.startswith("::ffff:") else a
        if a in ("127.0.0.1", "::1"):                 # proxy inverse local (Apache, Nginx) : l'adresse réelle est la dernière qu'il a ajoutée
            f = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip() if getattr(self, "headers", None) else ""
            a = f if re.fullmatch(r"[0-9a-fA-F.:]{3,45}", f) else a
        return a

    def envoyer(self, code, corps, typ="application/json; charset=utf-8", plus=()):
        if not isinstance(corps, (bytes, bytearray)):
            corps = json.dumps(corps, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        for k, v in (("Content-Type", typ), ("Content-Length", str(len(corps))), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "same-origin"), *plus):
            self.send_header(k, v)
        for c in self.cookies:
            self.send_header("Set-Cookie", c)
        self.cookies = []
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corps)

    def corps_recu(self, maxi):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > maxi or self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            raise Erreur("Requête trop volumineuse.", 413)
        return self.rfile.read(n) if n else b""

    def traiter(self):
        self.cookies = []
        url = urllib.parse.urlsplit(self.path)
        chemin = urllib.parse.unquote(url.path)
        try:
            q = {k: v[-1] for k, v in urllib.parse.parse_qs(url.query, keep_blank_values=True).items()}
            if chemin.startswith("/api/"):
                return self.api(chemin, q)
            for motif, f in S.CHEMINS:
                m = motif.match(chemin)
                if m:
                    return f(self, m, q)
            if self.command not in ("GET", "HEAD"):
                self.close_connection = True
                return self.envoyer(405, {"erreur": "Méthode refusée"})
            return self.fichier(chemin)
        except Erreur as e:
            self.envoyer(e.code, {"erreur": str(e)})
        except (ConnectionError, socket.timeout, ssl.SSLError):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self.close_connection = True
            self.envoyer(500, {"erreur": "Erreur interne. Le détail est dans le journal : sudo journalctl -u " + appli.SLUG})

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = traiter
    do_OPTIONS = do_PROPFIND = do_PROPPATCH = do_MKCOL = do_MOVE = do_COPY = do_LOCK = do_UNLOCK = traiter

    def fichier(self, chemin):
        nom = "index.html" if chemin == "/" else chemin.lstrip("/")
        f = core.WEB / nom
        if not re.fullmatch(r"[\w-]+\.(html|css|js|svg|png|jpg)", nom) or not f.is_file():
            return self.envoyer(404, b"Page introuvable", "text/plain; charset=utf-8")
        self.envoyer(200, f.read_bytes(), TYPES[f.suffix], (
            ("Cache-Control", "no-cache"),
            ("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; " + "; ".join("%s %s" % x for x in S.CSP.items()))))

    def identifier(self):
        a = self.headers.get("Authorization") or ""
        if a.startswith("Bearer "):
            j = un("SELECT * FROM jeton_api WHERE empreinte=?", core.empreinte(a[7:].strip()))
            u = un("SELECT * FROM utilisateur WHERE id=? AND actif=1", j["utilisateur_id"]) if j else None
            if not u:
                raise Erreur("Jeton d'API invalide.", 401)
            executer("UPDATE jeton_api SET vu=? WHERE id=?", maintenant(), j["id"])
            u["_api"], u["_csrf"], u["_ip"] = True, "", self.ip
            return u
        m = re.search(r"(?:^|;\s*)%s=([\w-]+)" % COOKIE, self.headers.get("Cookie") or "")
        u = core.lire_session(m.group(1)) if m else None
        if u:
            u["_ip"] = self.ip
        return u

    def api(self, chemin, q):
        for methode, motif, f, public, flux in ROUTES:
            m = motif.match(chemin)
            if not m or methode != self.command:
                continue
            if flux:
                self.close_connection = True          # si la fonction échoue avant d'avoir tout lu, la suite serait illisible
            else:
                brut = self.corps_recu(CORPS_MAX)
            u = None if public else self.identifier()
            if not public and not u:
                raise Erreur("Session expirée : reconnectez-vous.", 401)
            if methode != "GET" and not public and not u.get("_api") and not secrets.compare_digest((self.headers.get("X-MCIE-Jeton") or "").encode(), u["_csrf"].encode()):
                raise Erreur("Jeton de sécurité absent : rechargez la page.", 403)
            if public and methode != "GET" and not flux and "json" not in (self.headers.get("Content-Type") or ""):
                raise Erreur("Requête refusée.", 403)
            if u and u["doit_changer"] and u["source"] != "annuaire" and not u.get("_api") and f not in (moi, moi_maj, deconnexion):
                raise Erreur("Changez d'abord votre mot de passe.", 403)
            if flux:
                x = None
            elif f is doc_ajouter:
                x = brut
            else:
                try:
                    x = json.loads(brut.decode("utf-8")) if brut else {}
                except ValueError:
                    raise Erreur("JSON illisible.")
                if not isinstance(x, dict):
                    raise Erreur("Un objet JSON est attendu.")
            try:
                r = f(self, u, q, x, *m.groups())
            except (ValueError, TypeError, OverflowError) as e:
                traceback.print_exc()
                raise Erreur("Valeur invalide : %s" % e)
            if r is None and flux:
                return None                            # la fonction a déjà répondu
            if isinstance(r, Brut):
                nom = urllib.parse.quote(r.nom or "fichier")
                return self.envoyer(200, r.corps, r.type, (("Content-Disposition", "%s; filename*=UTF-8''%s" % ("inline" if r.inline else "attachment", nom)), ("Cache-Control", "private, no-store"),
                                                           *((("Content-Security-Policy", "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src 'self'"),) if r.type != "application/pdf" else ())))
            return self.envoyer(200, r, plus=(("Cache-Control", "no-store"),))
        self.close_connection = True
        raise Erreur("Adresse inconnue.", 404)

    def envoyer_fichier(self, chemin, typ, nom, inline=False, plus=()):
        """Envoie un fichier du disque sans le charger en mémoire, avec reprise (en-tête Range)."""
        taille = os.path.getsize(chemin)
        a, b, code = 0, taille - 1, 200
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if m and (m.group(1) or m.group(2)) and taille:
            if m.group(1):
                a, b = int(m.group(1)), min(int(m.group(2) or b), b)
            else:
                a = max(0, taille - int(m.group(2)))
            if a > b:
                return self.envoyer(416, b"", "text/plain", (("Content-Range", "bytes */%d" % taille),))
            code = 206
        self.send_response(code)
        ent = [("Content-Type", typ), ("Content-Length", str(b - a + 1)), ("Accept-Ranges", "bytes"), ("X-Content-Type-Options", "nosniff"), ("Cache-Control", "private, no-cache"),
               ("Content-Disposition", "%s; filename*=UTF-8''%s" % ("inline" if inline else "attachment", urllib.parse.quote(nom)))]
        if typ != "application/pdf":
            ent.append(("Content-Security-Policy", "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; media-src 'self'"))
        if code == 206:
            ent.append(("Content-Range", "bytes %d-%d/%d" % (a, b, taille)))
        for k, v in ent + list(plus):
            self.send_header(k, v)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(chemin, "rb") as f:
            f.seek(a)
            reste = b - a + 1
            while reste:
                bloc = f.read(min(262144, reste))
                if not bloc:
                    break
                self.wfile.write(bloc)
                reste -= len(bloc)


class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64
    https = False
    ctx = None

    def __init__(self, adresse, *a):
        if ":" in adresse[0]:
            self.address_family = socket.AF_INET6
        super().__init__(adresse, *a)

    def get_request(self):
        s, a = super().get_request()
        if self.ctx:                                  # la négociation TLS se fait dans le fil du client : un client lent ne bloque personne
            s.settimeout(60)
            s = self.ctx.wrap_socket(s, server_side=True, do_handshake_on_connect=False)
        return s, a

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (OSError, ssl.SSLError)):
            super().handle_error(request, client_address)


def lancer():
    c = core.conf()
    core.initialiser()
    srv = Serveur((c["ecoute"], int(c["port"])), Gestion)
    if c["https"]:
        srv.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        srv.ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        srv.ctx.load_cert_chain(c["cert"], c["cle"])
        srv.https = True
    planifie.demarrer()
    for f in S.DEMARRAGE:
        f()
    print("%s %s : http%s://%s:%s/" % (appli.PRODUIT, appli.VERSION, "s" if srv.https else "", c["ecoute"], c["port"]), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
