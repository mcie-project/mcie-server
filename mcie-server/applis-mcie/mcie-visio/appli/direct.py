# -*- coding: utf-8 -*-
"""MCIE Visio : réunions en cours. WebSocket écrit avec la bibliothèque standard (RFC 6455).
Le serveur met les participants en relation et transporte le tchat, les notes et le tableau ; la vidéo et le son vont directement d'un navigateur à l'autre."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import select
import socket
import ssl
import struct
import threading
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlsplit

from mcsocle import core
from mcsocle import registre as S
from mcsocle.core import Erreur, executer, inserer, maintenant, modifier, param, tous, un, val

SALLES, V, TICKETS = {}, threading.RLock(), {}
MAXI = 262144
COULEURS = ["#3987e5", "#2fa36b", "#c98500", "#d9485f", "#8a6de0", "#12a5c4", "#cf5fa6", "#dd7a2b"]


class Fin(Exception):
    pass


class Prise:
    """Un WebSocket. Un seul fil lit et écrit (une connexion TLS ne supporte pas les deux à la fois) ; les autres déposent leurs messages dans la file."""

    def __init__(self, sock):
        self.s, self.file, self.ferme = sock, deque(), False
        self.a, self.b = socket.socketpair()
        self.a.setblocking(False), self.b.setblocking(False)
        self.tampon = bytearray()

    def envoyer(self, d):
        if not self.ferme and len(self.file) < 3000:
            self.file.append(json.dumps(d, ensure_ascii=False).encode())
            try:
                self.b.send(b"x")
            except OSError:
                pass

    def trame(self, op, d=b""):
        n = len(d)
        e = bytes([0x80 | op]) + (bytes([n]) if n < 126 else b"\x7e" + struct.pack(">H", n) if n < 65536 else b"\x7f" + struct.pack(">Q", n))
        self.s.sendall(e + d)

    def _vider(self):
        while self.file:
            self.trame(1, self.file.popleft())

    def _trame_lue(self):
        """(op, fin, données) si une trame complète est dans le tampon."""
        t = self.tampon
        if len(t) < 2:
            return None
        op, n, i = t[0] & 15, t[1] & 127, 2
        if t[0] & 0x70 or not t[1] & 0x80:
            raise Fin("trame invalide")
        if n == 126:
            if len(t) < 4:
                return None
            n, i = struct.unpack(">H", t[2:4])[0], 4
        elif n == 127:
            if len(t) < 10:
                return None
            n, i = struct.unpack(">Q", t[2:10])[0], 10
        if n > MAXI:
            raise Fin("message trop long")
        if len(t) < i + 4 + n:
            return None
        cle, d = bytes(t[i:i + 4]), bytes(t[i + 4:i + 4 + n])
        r = (op, t[0] & 0x80, (int.from_bytes(d, "big") ^ int.from_bytes((cle * (n // 4 + 1))[:n], "big")).to_bytes(n, "big") if n else b"")
        del t[:i + 4 + n]
        return r

    def messages(self):
        """Produit les messages reçus ; envoie en même temps ceux de la file."""
        self.s.settimeout(15)
        vu, sonde, morceaux = time.time(), 0, b""
        credit, avant = 400.0, time.time()
        while True:
            f = self._trame_lue()
            while f:
                vu = time.time()
                credit = min(400, credit + (vu - avant) * 120) - 1          # 120 messages par seconde en moyenne
                avant = vu
                if credit < 0:
                    raise Fin("trop de messages")
                op, fin, d = f
                if op == 8:
                    raise Fin("fermé")
                if op == 9:
                    self.trame(10, d[:125])
                elif op in (0, 1):
                    morceaux += d
                    if len(morceaux) > MAXI:
                        raise Fin("message trop long")
                    if fin:
                        m, morceaux = morceaux, b""
                        yield json.loads(m)
                elif op != 10:
                    raise Fin("données binaires refusées")
                f = self._trame_lue()
            self._vider()
            if self.ferme:
                self.trame(8, struct.pack(">H", 1000))
                raise Fin("fermé par le serveur")
            attente = getattr(self.s, "pending", lambda: 0)()
            r = [self.s] if attente else select.select([self.s, self.a], [], [], 5)[0]
            if self.a in r:
                try:
                    self.a.recv(4096)
                except OSError:
                    pass
            if self.s in r:
                try:
                    d = self.s.recv(65536)
                except ssl.SSLWantReadError:
                    continue
                if not d:
                    raise Fin("coupé")
                self.tampon += d
            t = time.time()
            if t - vu > 45:
                raise Fin("sans réponse")
            if t - vu > 15 and t - sonde > 10:
                self.trame(9)
                sonde = t

    def clore(self):
        self.ferme = True
        try:
            self.b.send(b"x")
        except OSError:
            pass


def accepter(h):
    """Négocie le passage en WebSocket."""
    c = h.headers.get("Sec-WebSocket-Key") or ""
    if h.command != "GET" or "websocket" not in (h.headers.get("Upgrade") or "").lower() or h.headers.get("Sec-WebSocket-Version") != "13" or len(c) != 24:
        raise Erreur("Une connexion WebSocket est attendue.", 400)
    o = h.headers.get("Origin")
    if o and urlsplit(o).netloc != h.headers.get("Host"):
        raise Erreur("Origine refusée.", 403)
    h.close_connection = True
    h.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n" % base64.b64encode(hashlib.sha1((c + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()).encode())
    h.wfile.flush()
    return Prise(h.connection)


# ------------------------------------------------------------------ participants et salles
class Personne:
    def __init__(self, prise, nom, uid, animateur):
        self.id, self.prise, self.nom, self.uid, self.anime = secrets.token_hex(6), prise, nom, uid, animateur
        self.etat = dict(micro=False, camera=False, ecran=False, main=False, enregistre=False)
        self.presence, self.couleur, self.dedans, self.jeton = None, "", False, secrets.token_urlsafe(18)

    def fiche(self):
        return dict(id=self.id, nom=self.nom, animateur=self.anime, invite=self.uid is None, couleur=self.couleur, **self.etat)

    def dire(self, t, **k):
        self.prise.envoyer(dict(k, t=t))


class Salle:
    def __init__(self, r):
        self.id, self.code, self.gens, self.attente, self.verrou = r["id"], r["code"], {}, {}, False
        self.tableau, self.notes, self.plume, self.sondages, self.n = json.loads(r["tableau"] or "[]"), r["notes"] or "", (None, 0), {}, 0
        self.seance = inserer("seance", dict(reunion_id=self.id, debut=maintenant()))
        self.debut, self.maxi = time.time(), 0

    def tous(self, t, sauf=None, **k):
        for p in list(self.gens.values()):
            if p is not sauf:
                p.dire(t, **k)

    def animateurs(self, t, **k):
        for p in list(self.gens.values()):
            if p.anime:
                p.dire(t, **k)

    def entrer(self, p):
        r = un("SELECT * FROM reunion WHERE id=?", self.id)
        self.n += 1
        p.couleur, p.dedans = COULEURS[(self.n - 1) % len(COULEURS)], True
        p.presence = inserer("presence", dict(seance_id=self.seance, utilisateur_id=p.uid, nom=p.nom, invite=0 if p.uid else 1, arrivee=maintenant()))
        p.dire("bienvenue", moi=p.fiche(), gens=[g.fiche() for g in self.gens.values()], glace=glace(p.id), tableau=self.tableau, notes=self.notes, verrou=self.verrou, sondages=[self.sondage_pour(s, p) for s in self.sondages.values()],
               attente=[dict(id=a.id, nom=a.nom) for a in self.attente.values()] if p.anime else [], jeton=p.jeton, depuis=int(time.time() - self.debut), nom=r["nom"], muet=bool(r["muet"]) and not p.anime,
               messages=[dict(nom=m["nom"], texte=m["texte"], date=m["date"], fichier=json.loads(m["fichier"]) if m["fichier"] else None) for m in tous("SELECT * FROM message WHERE seance_id=? ORDER BY id DESC LIMIT 100", self.seance)][::-1])
        self.tous("arrive", p=p.fiche())
        self.gens[p.id] = p
        if len(self.gens) > self.maxi:
            self.maxi = len(self.gens)
            executer("UPDATE seance SET maxi=? WHERE id=?", self.maxi, self.seance)

    def sortir(self, p):
        if self.attente.pop(p.id, None):
            self.animateurs("attente_moins", id=p.id)
        if self.gens.pop(p.id, None):
            executer("UPDATE presence SET depart=? WHERE id=?", maintenant(), p.presence)
            if self.plume[0] == p.id:
                self.plume = (None, 0)
                self.tous("plume", id=None)
            self.tous("part", id=p.id)
            if self.gens and not any(g.anime for g in self.gens.values()):       # il reste toujours quelqu'un pour animer, compte interne de préférence
                s = next((g for g in self.gens.values() if g.uid), None)
                if s:
                    s.anime = True
                    self.tous("fiche", p=s.fiche())
                    s.dire("attente", l=[dict(id=a.id, nom=a.nom) for a in self.attente.values()])
        if not self.gens and not self.attente:
            self.clore()

    def clore(self):
        SALLES.pop(self.id, None)
        t = json.dumps(self.tableau)
        modifier("reunion", self.id, dict(notes=self.notes, tableau=t if len(t) < 4000000 else "[]"))
        executer("UPDATE seance SET fin=? WHERE id=?", maintenant(), self.seance)
        if not self.maxi:
            executer("DELETE FROM seance WHERE id=?", self.seance)
        for s in self.sondages.values():
            inserer("sondage", dict(reunion_id=self.id, seance_id=self.seance, question=s["question"], options=json.dumps(s["options"], ensure_ascii=False), votes=json.dumps(self.compte(s)), votants=len(s["votes"]), date=s["date"]))

    # --- sondages
    @staticmethod
    def compte(s):
        return [sum(1 for v in s["votes"].values() if i in v) for i in range(len(s["options"]))]

    def sondage_pour(self, s, p):
        mien = s["votes"].get(p.uid or p.id)
        vu = mien is not None or not s["ouvert"] or p.anime
        return dict(id=s["id"], question=s["question"], options=s["options"], multi=s["multi"], ouvert=s["ouvert"], mien=mien, votants=len(s["votes"]), resultats=self.compte(s) if vu else None)

    def sondage_dire(self, s):
        for p in list(self.gens.values()):
            p.dire("sondage", s=self.sondage_pour(s, p))


def salle(r):
    with V:
        if r["id"] not in SALLES:
            SALLES[r["id"]] = Salle(r)
        return SALLES[r["id"]]


def secret_turn():
    try:
        return (Path(core.CONF_PATH).parent / "turn.secret").read_text().strip()
    except OSError:
        return ""


def glace(ident):
    """Serveurs STUN et TURN. Les identifiants TURN sont temporaires (12 heures) ; le secret reste sur le serveur. {HOTE} est remplacé par l'adresse vue par le navigateur."""
    p, r, s = param(), [], secret_turn()
    if p["stun"]:
        r.append(dict(urls=["stun:" + x.strip() for x in p["stun"].split(",") if x.strip()]))
    if p["turn_actif"] and s:
        h, n = p["turn_hote"] or "{HOTE}", p["turn_port"]
        u = "%d:%s" % (time.time() + 43200, ident)
        r.append(dict(urls=["stun:%s:%s" % (h, n)]))
        r.append(dict(urls=["turn:%s:%s?transport=udp" % (h, n), "turn:%s:%s?transport=tcp" % (h, n)], username=u, credential=base64.b64encode(hmac.new(s.encode(), u.encode(), "sha1").digest()).decode()))
    return r


# ------------------------------------------------------------------ messages reçus
def traiter(z, p, m):
    t = m.get("t")
    if t == "etat":
        for k in p.etat:
            if k in m:
                p.etat[k] = bool(m[k])
        z.tous("fiche", p=p.fiche())
    elif t == "signal":
        g = z.gens.get(m.get("a"))
        if g:
            g.dire("signal", de=p.id, d=m.get("d"))
    elif t == "chat":
        x = str(m.get("texte") or "").strip()[:4000]
        if not x:
            return
        d = dict(de=p.id, nom=p.nom, texte=x, date=maintenant())
        if m.get("a"):                                       # message privé : transmis, jamais enregistré
            g = z.gens.get(m["a"])
            if g:
                g.dire("chat", **dict(d, prive=p.nom))
                p.dire("chat", **dict(d, prive_a=g.nom))
            return
        inserer("message", dict(reunion_id=z.id, seance_id=z.seance, auteur_id=p.uid, nom=p.nom, date=d["date"], texte=x))
        z.tous("chat", **d)
    elif t == "reaction":
        if m.get("e") in ("👍", "👏", "❤️", "😂", "😮", "🎉", "✅", "❌"):
            z.tous("reaction", id=p.id, nom=p.nom, e=m["e"])
    elif t == "trait":
        d = m.get("d")
        if not isinstance(d, dict) or len(json.dumps(d)) > 60000 or len(z.tableau) >= 4000:
            return
        o = dict(id=str(d.get("id"))[:24], par=p.id, o=str(d.get("o"))[:8], c=str(d.get("c")) if re.fullmatch(r"#[0-9a-f]{6}", str(d.get("c"))) else "#ffffff", w=max(1, min(40, float(d.get("w") or 3))), p=[round(float(v), 1) for v in d.get("p", [])[:6000]], x=str(d.get("x") or "")[:300])
        z.tableau.append(o)
        z.tous("trait", d=o)
    elif t == "trait_moins":
        i = str(m.get("id"))
        z.tableau = [o for o in z.tableau if o["id"] != i]
        z.tous("trait_moins", id=i)
    elif t == "tableau_vider" and p.anime:
        z.tableau = []
        z.tous("tableau", l=[], par=p.nom)
    elif t == "tableau_montrer" and p.anime:
        z.tous("montrer", sauf=p, par=p.nom)
    elif t == "plume":                                       # les notes s'écrivent à une personne à la fois
        q, quand = z.plume
        if q in (None, p.id) or time.time() - quand > 12 or q not in z.gens:
            z.plume = (p.id, time.time())
            z.tous("plume", id=p.id, nom=p.nom)
        else:
            p.dire("plume", id=q, nom=z.gens[q].nom)
    elif t == "notes" and z.plume[0] == p.id:
        z.notes, z.plume = str(m.get("texte") or "")[:100000], (p.id, time.time())
        z.tous("notes", sauf=p, texte=z.notes, nom=p.nom)
    elif t == "plume_fin" and z.plume[0] == p.id:
        z.plume = (None, 0)
        z.tous("plume", id=None)
    elif t == "sondage" and p.anime:
        o = [str(x).strip()[:200] for x in m.get("options", []) if str(x).strip()][:10]
        q = str(m.get("question") or "").strip()[:300]
        if q and len(o) > 1 and len(z.sondages) < 50:
            s = z.sondages[secrets.token_hex(4)] = dict(id="", question=q, options=o, multi=bool(m.get("multi")), ouvert=True, votes={}, date=maintenant())
            s["id"] = next(k for k, v in z.sondages.items() if v is s)
            z.sondage_dire(s)
    elif t == "vote":
        s = z.sondages.get(m.get("id"))
        if s and s["ouvert"]:
            v = sorted({int(i) for i in m.get("v", []) if 0 <= int(i) < len(s["options"])})
            if v:
                s["votes"][p.uid or p.id] = v if s["multi"] else v[:1]
                z.sondage_dire(s)
    elif t == "sondage_clore" and p.anime:
        s = z.sondages.get(m.get("id"))
        if s:
            s["ouvert"] = False
            z.sondage_dire(s)
    elif t == "nom":
        n = str(m.get("nom") or "").strip()[:60]
        if n and p.uid is None:
            p.nom = n
            modifier("presence", p.presence, dict(nom=n))
            z.tous("fiche", p=p.fiche())
    elif t == "animer" and p.anime:
        animer(z, p, m)


def animer(z, p, m):
    q, g = m.get("quoi"), z.gens.get(m.get("a"))
    if q == "muet" and g:
        g.dire("couper", quoi="micro", par=p.nom)
    elif q == "camera" and g:
        g.dire("couper", quoi="camera", par=p.nom)
    elif q == "tous_muets":
        for x in list(z.gens.values()):
            if x is not p and not x.anime:
                x.dire("couper", quoi="micro", par=p.nom)
    elif q == "animateur" and g:
        if g is p and sum(1 for x in z.gens.values() if x.anime) == 1:
            return p.dire("erreur", texte="Nommez d'abord un autre animateur.")
        g.anime = not g.anime
        z.tous("fiche", p=g.fiche())
        if g.anime:
            g.dire("attente", l=[dict(id=a.id, nom=a.nom) for a in z.attente.values()])
    elif q == "exclure" and g and g is not p:
        g.dire("fin", texte="Un animateur vous a retiré de la réunion.")
        g.prise.clore()
    elif q == "verrou":
        z.verrou = bool(m.get("oui"))
        z.tous("verrou", oui=z.verrou, par=p.nom)
    elif q in ("admettre", "refuser"):
        for i in ([m["a"]] if m.get("a") else list(z.attente)):
            a = z.attente.get(i)
            if not a:
                continue
            if q == "refuser":
                a.dire("fin", texte="Votre demande n'a pas été acceptée.")
                a.prise.clore()
            elif len(z.gens) >= maximum():
                return p.dire("erreur", texte="La réunion est complète.")
            else:
                del z.attente[i]
                z.entrer(a)
            z.attente.pop(i, None)
            z.animateurs("attente_moins", id=i)
    elif q == "baisser" and g:
        g.etat["main"] = False
        z.tous("fiche", p=g.fiche())
    elif q == "fin":
        for x in list(z.gens.values()) + list(z.attente.values()):
            x.dire("fin", texte="La réunion est terminée.")
            x.prise.clore()


def maximum():
    return max(2, min(12, int(param("participants_max") or 8)))


def websocket(h, m, q):
    with V:
        t = TICKETS.pop(q.get("ticket") or "", None)
    if not t or time.time() > t["fin"]:
        raise Erreur("Accès expiré : rejoignez de nouveau la réunion.", 403)
    pr = accepter(h)
    p = Personne(pr, t["nom"], t["uid"], t["anime"])
    r = un("SELECT * FROM reunion WHERE id=?", t["reunion"])
    z = None
    try:
        with V:
            z = salle(r)
            if len(z.gens) >= maximum():
                p.dire("fin", texte="La réunion est complète (%d participants au maximum)." % maximum())
                pr.clore()
            elif z.verrou and not p.anime:
                p.dire("fin", texte="La réunion est verrouillée par un animateur.")
                pr.clore()
            elif not p.anime and (r["attente"] == "tous" or r["attente"] == "invites" and p.uid is None):
                z.attente[p.id] = p
                p.dire("patienter", anime=any(g.anime for g in z.gens.values()))
                z.animateurs("attente_plus", p=dict(id=p.id, nom=p.nom))
            else:
                z.entrer(p)
        for msg in pr.messages():
            if not isinstance(msg, dict):
                continue
            with V:
                if p.dedans:
                    try:
                        traiter(z, p, msg)
                    except (ValueError, TypeError, KeyError, AttributeError):
                        p.dire("erreur", texte="Message invalide.")
    except (Fin, OSError, ValueError):
        pass
    finally:
        with V:
            if z:
                z.sortir(p)
        pr.ferme = True
        pr.a.close(), pr.b.close()


S.CHEMINS.append((re.compile(r"^/ws$"), websocket))


def ticket(r, nom, uid, anime):
    with V:
        for k in [k for k, v in TICKETS.items() if v["fin"] < time.time()]:
            del TICKETS[k]
        j = secrets.token_urlsafe(24)
        TICKETS[j] = dict(reunion=r["id"], nom=nom, uid=uid, anime=anime, fin=time.time() + 60)
    return j


def en_cours():
    with V:
        return {i: len(z.gens) for i, z in SALLES.items()}


def personne_par_jeton(rid, j):
    """Participant présent dans la réunion, pour l'envoi de fichiers."""
    with V:
        z = SALLES.get(rid)
        return next(((z, p) for p in z.gens.values() if j and hmac.compare_digest(p.jeton, j)), None) if z else None


def reprise():
    """Après un arrêt brutal, les séances restées ouvertes sont fermées."""
    executer("UPDATE presence SET depart=(SELECT coalesce(max(m.date),presence.arrivee) FROM message m WHERE m.seance_id=presence.seance_id) WHERE depart IS NULL")
    executer("UPDATE seance SET fin=(SELECT max(depart) FROM presence p WHERE p.seance_id=seance.id) WHERE fin IS NULL")


S.DEMARRAGE.append(reprise)
_ = val
