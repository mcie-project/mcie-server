# -*- coding: utf-8 -*-
"""Socle MCIE : base de données, réglages, mots de passe, sessions, sauvegardes."""
import base64
import contextlib
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
import shutil
import sqlite3
import struct
import tarfile
import tempfile
import threading
import time
from pathlib import Path

import appli

from . import registre as S

CONF_PATH = Path(os.environ.get("MCIE_CONF", "/etc/%s/app.json" % appli.SLUG))
DATA = Path(os.environ.get("MCIE_DATA", "/var/lib/" + appli.SLUG))
BASE = DATA / "app.db"
DOCS = DATA / "documents"
SAUV = DATA / "sauvegardes"
WEB = Path(__file__).resolve().parent.parent / "web"
CONF_DEFAUT = {"ecoute": "0.0.0.0", "port": appli.PORT, "https": True, "cert": "/etc/%s/tls/app.crt" % appli.SLUG, "cle": "/etc/%s/tls/app.key" % appli.SLUG}

_local = threading.local()
_ecriture = threading.RLock()


class Erreur(Exception):
    """Erreur affichée à l'utilisateur."""

    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def conf():
    d = dict(CONF_DEFAUT)
    if CONF_PATH.exists():
        d.update(json.loads(CONF_PATH.read_text("utf-8")))
    return d


# ------------------------------------------------------------------ dates
def maintenant():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def lire_date(s):
    s = str(s).replace("T", " ").strip()
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(s, f)
        except ValueError:
            pass
    raise Erreur("Date invalide : %s" % s)


def ecrire_date(d):
    return d.strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------------ base
def db():
    cx = getattr(_local, "cx", None)
    if cx is None or getattr(_local, "base", None) != BASE:
        cx = sqlite3.connect(str(BASE), timeout=30, isolation_level=None)
        cx.row_factory = sqlite3.Row
        cx.execute("PRAGMA journal_mode=WAL")
        cx.execute("PRAGMA synchronous=NORMAL")
        cx.create_function("sansaccent", 1, sans_accent, deterministic=True)
        _local.cx, _local.base, _local.niveau = cx, BASE, 0
    return cx


def fermer():
    cx = getattr(_local, "cx", None)
    if cx is not None:
        cx.close()
        _local.cx = None


def sans_accent(s):
    import unicodedata
    if s is None:
        return ""
    return "".join(x for x in unicodedata.normalize("NFD", str(s)) if unicodedata.category(x) != "Mn").lower()


@contextlib.contextmanager
def tx():
    """Transaction d'écriture (imbriquable) : tout est enregistré, ou rien."""
    with _ecriture:
        cx = db()
        if _local.niveau == 0:
            cx.execute("BEGIN IMMEDIATE")
        _local.niveau += 1
        try:
            yield cx
        except BaseException:
            _local.niveau -= 1
            if _local.niveau == 0:
                cx.execute("ROLLBACK")
            raise
        _local.niveau -= 1
        if _local.niveau == 0:
            cx.execute("COMMIT")


def tous(sql, *a):
    return [dict(r) for r in db().execute(sql, a)]


def un(sql, *a):
    r = db().execute(sql, a).fetchone()
    return dict(r) if r else None


def val(sql, *a):
    r = db().execute(sql, a).fetchone()
    return r[0] if r else None


def inserer(table, d):
    k = list(d)
    with tx() as cx:
        return cx.execute("INSERT INTO %s(%s) VALUES(%s)" % (table, ",".join(k), ",".join("?" * len(k))), [d[x] for x in k]).lastrowid


def modifier(table, i, d):
    if d:
        with tx() as cx:
            cx.execute("UPDATE %s SET %s WHERE id=?" % (table, ",".join("%s=?" % k for k in d)), list(d.values()) + [i])


def executer(sql, *a):
    with tx() as cx:
        return cx.execute(sql, a)


def initialiser():
    """Crée ou met à niveau la base (colonnes manquantes ajoutées, données conservées)."""
    DATA.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(exist_ok=True)
    SAUV.mkdir(exist_ok=True)
    os.chmod(DATA, 0o750)
    if not BASE.exists():
        os.close(os.open(str(BASE), os.O_CREAT | os.O_RDWR, 0o600))
    cx = db()
    for x in S.SQL:
        cx.executescript(x)
    tables = {}
    for o in S.OBJETS.values():
        t = tables.setdefault(o["table"], {})
        for ch in o["champs"]:
            if ch["type"] != "password":
                t[ch["nom"]] = "%s %s" % (ch["nom"], S.SQL_TYPES.get(ch["type"], "TEXT"))
    for t, cols in S.COLONNES_PLUS.items():
        for x in cols:
            tables[t][x.split()[0]] = x
    for t in tables:
        tables[t]["cree"], tables[t]["modifie"] = "cree TEXT", "modifie TEXT"
    neuf = not val("SELECT 1 FROM sqlite_master WHERE name='utilisateur'")
    with tx():
        for t, cols in tables.items():
            db().execute("CREATE TABLE IF NOT EXISTS %s(id INTEGER PRIMARY KEY AUTOINCREMENT)" % t)
            deja = {r["name"] for r in db().execute("PRAGMA table_info(%s)" % t)}
            for n, d in cols.items():
                if n not in deja:
                    db().execute("ALTER TABLE %s ADD COLUMN %s" % (t, d))
        db().execute("CREATE UNIQUE INDEX IF NOT EXISTS u_login ON utilisateur(login COLLATE NOCASE)")
        if neuf:
            for f in S.PREMIERE_FOIS:
                f()


# ------------------------------------------------------------------ réglages
def param(cle=None):
    if cle is not None:
        v = val("SELECT valeur FROM param WHERE cle=?", cle)
        return json.loads(v) if v is not None else S.PARAMS.get(cle)
    d = dict(S.PARAMS)
    d.update({r["cle"]: json.loads(r["valeur"]) for r in tous("SELECT * FROM param") if r["cle"] in S.PARAMS})
    return d


def regler(d):
    with tx() as cx:
        for k, v in d.items():
            if k not in S.PARAMS:
                continue
            defaut = S.PARAMS[k]
            if isinstance(defaut, int):
                try:
                    v = int(v or 0)
                except (TypeError, ValueError):
                    raise Erreur("Valeur numérique attendue pour « %s »" % k)
            else:
                v = str(v or "").strip() if k not in S.SECRETS else str(v or "")
            cx.execute("INSERT INTO param VALUES(?,?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur", (k, json.dumps(v)))


def journal(u, action, objet="", objet_id=None, detail="", ip=""):
    inserer("journal", dict(date=maintenant(), utilisateur_id=(u or {}).get("id"), auteur=nom_de(u) if u else "système", objet=objet,
                            objet_id=objet_id, action=action, detail=str(detail)[:4000], ip=ip or (u or {}).get("_ip", "")))


def nom_de(u):
    if not u:
        return ""
    return (" ".join(x for x in (u.get("prenom"), u.get("nom")) if x)) or u.get("login") or ""


# ------------------------------------------------------------------ mots de passe, 2FA, sessions
MDP_MIN = 12


def hacher(mdp):
    sel = secrets.token_bytes(16)
    return "pbkdf2$600000$%s$%s" % (sel.hex(), hashlib.pbkdf2_hmac("sha256", mdp.encode(), sel, 600000).hex())


_LEURRE = "pbkdf2$600000$%s$%s" % ("00" * 16, "00" * 32)


def verifier_mdp(mdp, h):
    """Même durée que le compte existe ou non (pas d'indice pour un attaquant)."""
    try:
        _, n, sel, attendu = (h or _LEURRE).split("$")
        r = hashlib.pbkdf2_hmac("sha256", mdp.encode(), bytes.fromhex(sel), int(n)).hex()
        return hmac.compare_digest(r, attendu) and bool(h)
    except (ValueError, TypeError):
        return False


def controler_mdp(mdp, login=""):
    if len(mdp or "") < MDP_MIN:
        raise Erreur("Mot de passe trop court : %d caractères minimum." % MDP_MIN)
    if login and login.lower() in mdp.lower():
        raise Erreur("Le mot de passe ne doit pas contenir l'identifiant.")
    if len(set(mdp)) < 5:
        raise Erreur("Mot de passe trop simple.")


def totp(secret, quand=None):
    k = base64.b32decode(secret + "=" * (-len(secret) % 8))
    m = hmac.new(k, struct.pack(">Q", int((quand or time.time()) // 30)), hashlib.sha1).digest()
    o = m[-1] & 15
    return "%06d" % ((struct.unpack(">I", m[o:o + 4])[0] & 0x7FFFFFFF) % 1000000)


def totp_ok(secret, code):
    code = "".join(x for x in str(code or "") if x.isdigit())
    return len(code) == 6 and any(hmac.compare_digest(totp(secret, time.time() + d), code) for d in (-30, 0, 30))


def empreinte(jeton):
    return hashlib.sha256(jeton.encode()).hexdigest()


def ouvrir_session(uid, ip, agent):
    j = secrets.token_urlsafe(32)
    t = time.time()
    inserer("session", dict(jeton=empreinte(j), utilisateur_id=uid, csrf=secrets.token_urlsafe(24), cree=t, vu=t, ip=ip, agent=(agent or "")[:200]))
    modifier("utilisateur", uid, {"derniere_connexion": maintenant()})
    return j


def lire_session(j):
    if not j:
        return None
    s = un("SELECT * FROM session WHERE jeton=?", empreinte(j))
    if not s:
        return None
    t = time.time()
    if t - s["vu"] > param("session_heures") * 3600 or t - s["cree"] > 7 * 86400:
        executer("DELETE FROM session WHERE jeton=?", s["jeton"])
        return None
    u = un("SELECT * FROM utilisateur WHERE id=? AND actif=1", s["utilisateur_id"])
    if not u:
        return None
    if t - s["vu"] > 60:
        executer("UPDATE session SET vu=? WHERE jeton=?", t, s["jeton"])
    u["_csrf"], u["_session"] = s["csrf"], s["jeton"]
    return u


# ------------------------------------------------------------------ jours fériés
def paques(a):
    g, c, d = a % 19, a // 100, a % 100
    h = (19 * g + c - c // 4 - (c - (c + 8) // 25 + 1) // 3 + 15) % 30
    i = (32 + 2 * (c % 4) + 2 * (d // 4) - h - d % 4) % 7
    m = (g + 11 * h + 22 * i) // 451
    n = h + i - 7 * m + 114
    return dt.date(a, n // 31, n % 31 + 1)


def feries_fr(a):
    p = paques(a)
    return {dt.date(a, m, j) for m, j in ((1, 1), (5, 1), (5, 8), (7, 14), (8, 15), (11, 1), (11, 11), (12, 25))} | {
        p + dt.timedelta(1), p + dt.timedelta(39), p + dt.timedelta(50)}


# ------------------------------------------------------------------ sauvegardes
def sauvegarder():
    """Archive cohérente (base + documents), même pendant l'utilisation."""
    SAUV.mkdir(parents=True, exist_ok=True)
    nom = "%s-%s.tar.gz" % (appli.SLUG, dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
    with tempfile.TemporaryDirectory(dir=str(DATA)) as d:
        copie = Path(d) / "app.db"
        src, dst = sqlite3.connect(str(BASE)), sqlite3.connect(str(copie))
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
        prov = SAUV / (nom + ".part")
        fd = os.open(str(prov), os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f, tarfile.open(fileobj=f, mode="w:gz") as t:
            t.add(str(copie), "app.db")
            if S.SAUVER_DOCUMENTS:
                t.add(str(DOCS), "documents")
        prov.rename(SAUV / nom)
    for vieux in sauvegardes()[max(1, param("sauvegarde_garder")):]:
        (SAUV / vieux["nom"]).unlink(missing_ok=True)
    return nom


def sauvegardes():
    return [dict(nom=p.name, taille=p.stat().st_size, date=dt.datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"))
            for p in sorted(SAUV.glob(appli.SLUG + "-*.tar.gz"), reverse=True)]


def restaurer(chemin):
    """À lancer service arrêté (commande …-restaurer)."""
    with tempfile.TemporaryDirectory(dir=str(DATA)) as d:
        with tarfile.open(str(chemin), "r:gz") as t:
            t.extractall(d, filter="data")
        neuve = Path(d) / "app.db"
        if not neuve.is_file():
            raise Erreur("Cette archive ne contient pas de base %s" % appli.PRODUIT + ".")
        cx = sqlite3.connect(str(neuve))
        ok = cx.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and cx.execute("SELECT count(*) FROM utilisateur").fetchone()[0]
        cx.close()
        if not ok:
            raise Erreur("La base de l'archive est abîmée ou vide.")
        fermer()
        for ext in ("-wal", "-shm"):
            Path(str(BASE) + ext).unlink(missing_ok=True)
        if BASE.exists():
            shutil.copy2(str(BASE), str(BASE) + ".avant-restauration")
        shutil.move(str(neuve), str(BASE))
        os.chmod(BASE, 0o600)
        if (Path(d) / "documents").is_dir():
            if DOCS.exists():
                shutil.rmtree(DOCS)
            shutil.move(str(Path(d) / "documents"), str(DOCS))
    initialiser()


# ------------------------------------------------------------------ notifications
def notifier(uid, texte, url="", sujet=None, corps=None):
    """Alerte dans l'application, et par courriel si l'envoi est réglé."""
    inserer("notif", dict(utilisateur_id=uid, date=maintenant(), texte=str(texte)[:300], url=url))
    if sujet or corps:
        from . import courriel
        u = un("SELECT mail FROM utilisateur WHERE id=? AND actif=1", uid)
        if u and u["mail"]:
            lien = param("url").rstrip("/")
            courriel.en_file(u["mail"], sujet or texte, (corps or texte) + ("\n\n%s/#/%s" % (lien, url) if lien and url else ""))


def groupes_de(uid):
    return [r["groupe_id"] for r in tous("SELECT groupe_id FROM membre WHERE utilisateur_id=?", uid)]
