# -*- coding: utf-8 -*-
"""MCIE ITSM : base de données, réglages, mots de passe, sessions, heures ouvrées."""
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

from . import schema as S

CONF_PATH = Path(os.environ.get("MCIE_ITSM_CONF", "/etc/mcie-itsm/itsm.json"))
DATA = Path(os.environ.get("MCIE_ITSM_DATA", "/var/lib/mcie-itsm"))
BASE = DATA / "itsm.db"
DOCS = DATA / "documents"
SAUV = DATA / "sauvegardes"
WEB = Path(__file__).resolve().parent.parent / "web"
CONF_DEFAUT = {"ecoute": "0.0.0.0", "port": 10980, "https": True, "cert": "/etc/mcie-itsm/tls/itsm.crt", "cle": "/etc/mcie-itsm/tls/itsm.key"}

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
    cx.executescript(S.SQL)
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
        db().execute("CREATE INDEX IF NOT EXISTS i_actif ON actif(genre, supprime)")
        if neuf:
            d = maintenant()
            for t, noms in S.DEFAUTS_LISTES.items():
                for n in noms:
                    inserer(t, dict(nom=n, cree=d, modifie=d, **({"visible": 1} if t == "categorie" else {})))
            for n, p, tto, ttr in S.DEFAUT_SLA:
                inserer("sla", dict(nom=n, priorite=str(p), tto=tto, ttr=ttr, actif=1, cree=d, modifie=d))
            for i, (n, desc, rub, typ, cat, valid, q) in enumerate(S.DEFAUT_CATALOGUE):
                inserer("catalogue", dict(nom=n, description=desc, rubrique=rub, type=typ, ordre=(i + 1) * 10, actif=1, validation=valid, questions=q,
                                          categorie_id=val("SELECT id FROM categorie WHERE nom=?", cat), cree=d, modifie=d))
            inserer("groupe", dict(nom="Support informatique", assignable=1, cree=d, modifie=d))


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


# ------------------------------------------------------------------ heures ouvrées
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


class Calendrier:
    """Heures ouvrées de l'organisation, utilisées par les délais (SLA)."""

    def __init__(self, p=None):
        p = p or param()

        def hm(s, defaut):
            try:
                h, m = str(s).split(":")
                return dt.time(int(h), int(m))
            except ValueError:
                return defaut
        self.debut, self.fin = hm(p["heure_debut"], dt.time(8, 30)), hm(p["heure_fin"], dt.time(18, 0))
        if self.fin <= self.debut:
            self.debut, self.fin = dt.time(0, 0), dt.time(23, 59, 59)
        self.jours = {int(x) for x in str(p["jours_ouvres"]).split(",") if x.strip().isdigit() and 1 <= int(x) <= 7} or set(range(1, 8))
        self.fr = p["feries_fr"]
        self.plus = set()
        for x in str(p["feries"]).replace(";", ",").replace("\n", ",").split(","):
            if x.strip():
                with contextlib.suppress(Erreur):
                    self.plus.add(lire_date(x).date())
        self._cache = {}

    def ouvre(self, j):
        if j.isoweekday() not in self.jours or j in self.plus:
            return False
        if self.fr:
            if j.year not in self._cache:
                self._cache[j.year] = feries_fr(j.year)
            return j not in self._cache[j.year]
        return True

    def ajouter(self, depart, minutes):
        """Date atteinte après « minutes » de travail à partir de « depart »."""
        t, reste = depart, minutes * 60.0
        for _ in range(3700):
            if self.ouvre(t.date()):
                a = max(t, dt.datetime.combine(t.date(), self.debut))
                b = dt.datetime.combine(t.date(), self.fin)
                if a < b:
                    dispo = (b - a).total_seconds()
                    if reste <= dispo:
                        return a + dt.timedelta(seconds=reste)
                    reste -= dispo
            t = dt.datetime.combine(t.date() + dt.timedelta(1), dt.time(0, 0))
        return t

    def entre(self, a, b):
        """Minutes ouvrées entre deux dates."""
        s, j = 0.0, a.date()
        while j <= b.date():
            if self.ouvre(j):
                x, y = max(a, dt.datetime.combine(j, self.debut)), min(b, dt.datetime.combine(j, self.fin))
                if y > x:
                    s += (y - x).total_seconds()
            j += dt.timedelta(1)
        return int(s // 60)


# ------------------------------------------------------------------ sauvegardes
def sauvegarder():
    """Archive cohérente (base + documents), même pendant l'utilisation."""
    SAUV.mkdir(parents=True, exist_ok=True)
    nom = "mcie-itsm-%s.tar.gz" % dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    with tempfile.TemporaryDirectory(dir=str(DATA)) as d:
        copie = Path(d) / "itsm.db"
        src, dst = sqlite3.connect(str(BASE)), sqlite3.connect(str(copie))
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
        prov = SAUV / (nom + ".part")
        fd = os.open(str(prov), os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f, tarfile.open(fileobj=f, mode="w:gz") as t:
            t.add(str(copie), "itsm.db")
            t.add(str(DOCS), "documents")
        prov.rename(SAUV / nom)
    for vieux in sauvegardes()[max(1, param("sauvegarde_garder")):]:
        (SAUV / vieux["nom"]).unlink(missing_ok=True)
    return nom


def sauvegardes():
    return [dict(nom=p.name, taille=p.stat().st_size, date=dt.datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"))
            for p in sorted(SAUV.glob("mcie-itsm-*.tar.gz"), reverse=True)]


def restaurer(chemin):
    """À lancer service arrêté (commande mcie-itsm-restaurer)."""
    with tempfile.TemporaryDirectory(dir=str(DATA)) as d:
        with tarfile.open(str(chemin), "r:gz") as t:
            t.extractall(d, filter="data")
        neuve = Path(d) / "itsm.db"
        if not neuve.is_file():
            raise Erreur("Cette archive ne contient pas de base MCIE ITSM.")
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
