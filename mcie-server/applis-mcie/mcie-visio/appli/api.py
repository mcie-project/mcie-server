# -*- coding: utf-8 -*-
"""MCIE Visio : réunions, invitations, accès des invités, comptes rendus."""
import csv
import datetime as dt
import io
import json
import re
import secrets
import socket
import urllib.parse

import appli
from mcsocle import core, courriel, server
from mcsocle import registre as S
from mcsocle.core import Erreur, ecrire_date, executer, groupes_de, inserer, journal, lire_date, maintenant, modifier, nom_de, notifier, param, sans_accent, tous, tx, un, val
from mcsocle.objets import nom_ref
from mcsocle.server import Brut, route

from . import direct

ATTENTES = ("aucune", "invites", "tous")


def code_neuf():
    a = "abcdefghjkmnpqrstuvwxyz"
    while True:
        c = "-".join("".join(secrets.choice(a) for _ in range(n)) for n in (3, 4, 3))
        if not val("SELECT 1 FROM reunion WHERE code=?", c):
            return c


def role(u, r):
    """'proprietaire', 'animateur', 'invite' ou None."""
    if not u:
        return None
    if r["proprietaire_id"] == u["id"]:
        return "proprietaire"
    g = groupes_de(u["id"])
    i = tous("SELECT animateur FROM invitation WHERE reunion_id=? AND (utilisateur_id=? OR groupe_id IN (%s))" % ",".join("?" * len(g)), r["id"], u["id"], *g)
    return "animateur" if any(x["animateur"] for x in i) else "invite" if i else None


def charger(u, i, gerer=False):
    r = un("SELECT * FROM reunion WHERE id=?", int(i))
    ro = role(u, r) if r else None
    if not r or not (ro or u["profil"] == "admin"):
        raise Erreur("Réunion introuvable.", 404)
    if gerer and ro not in ("proprietaire", "animateur") and u["profil"] != "admin":
        raise Erreur("Seuls l'organisateur et les animateurs peuvent faire cela.", 403)
    return r, ro


def lien(r):
    return param("url").rstrip("/") + "/#/r/" + r["code"]


def public(r, u=None):
    d = {k: r[k] for k in ("id", "code", "nom", "description", "type", "debut", "duree", "attente", "invites", "muet", "annulee", "proprietaire_id", "cree")}
    d.update(mdp=bool(r["mdp_hash"]), organisateur=nom_ref("utilisateur", r["proprietaire_id"]), present=direct.en_cours().get(r["id"], 0))
    if u:
        d["role"] = role(u, r) or ("admin" if u["profil"] == "admin" else None)
    return d


# ------------------------------------------------------------------ liste et fiche
@route("GET", "reunions")
def reunions(h, u, q, x):
    g = groupes_de(u["id"])
    ou, a = "1=1", []
    if not (u["profil"] == "admin" and q.get("toutes")):
        ou, a = "(r.proprietaire_id=? OR r.id IN (SELECT reunion_id FROM invitation WHERE utilisateur_id=? OR groupe_id IN (%s)))" % ",".join("?" * len(g)), [u["id"], u["id"], *g]
    for m in (q.get("q") or "").split()[:5]:
        ou += " AND sansaccent(r.nom) LIKE ?"
        a.append("%" + sans_accent(m) + "%")
    hier = ecrire_date(dt.datetime.now() - dt.timedelta(hours=12))
    v = q.get("vue")
    if v == "passees":
        ou, tri = ou + " AND (r.type='immediate' OR r.type='planifiee' AND r.debut<?)", "coalesce(r.debut,r.cree) DESC"
        a.append(hier)
    elif v == "salles":
        ou, tri = ou + " AND r.type='permanente'", "sansaccent(r.nom)"
    else:
        ou, tri = ou + " AND r.type='planifiee' AND r.debut>=? AND r.annulee=0", "r.debut"
        a.append(hier)
    l = [public(r, u) for r in tous("SELECT r.* FROM reunion r WHERE %s ORDER BY %s LIMIT 300" % (ou, tri), *a)]
    if not v:
        l = [r for r in l if lire_date(r["debut"]) + dt.timedelta(minutes=r["duree"] or 60) > dt.datetime.now() or r["present"]]
        vus = {r["id"] for r in l}
        for i in direct.en_cours():                                    # réunions en cours, quel que soit leur type
            r = un("SELECT * FROM reunion WHERE id=?", i)
            if r and i not in vus and role(u, r):
                l.insert(0, public(r, u))
    return l


@route("GET", r"reunions/(\d+)")
def reunion(h, u, q, x, i):
    r, ro = charger(u, i)
    d = public(r, u)
    d["invitations"] = [dict(n, nom=nom_ref("utilisateur", n["utilisateur_id"]) if n["utilisateur_id"] else nom_ref("groupe", n["groupe_id"]) if n["groupe_id"] else n["mail"]) for n in tous("SELECT * FROM invitation WHERE reunion_id=? ORDER BY id", r["id"])]
    d["notes"], d["tableau"] = r["notes"], len(json.loads(r["tableau"] or "[]"))
    d["seances"] = tous("SELECT * FROM seance WHERE reunion_id=? ORDER BY id DESC LIMIT 100", r["id"])
    for s in d["seances"]:
        s["gens"] = tous("SELECT nom,invite,arrivee,depart FROM presence WHERE seance_id=? ORDER BY id", s["id"])
        s["messages"] = [dict(m, fichier=json.loads(m["fichier"]) if m["fichier"] else None) for m in tous("SELECT nom,date,texte,fichier FROM message WHERE seance_id=? ORDER BY id", s["id"])]
        s["sondages"] = [dict(z, options=json.loads(z["options"]), votes=json.loads(z["votes"])) for z in tous("SELECT * FROM sondage WHERE seance_id=? ORDER BY id", s["id"])]
    d["gerer"] = ro in ("proprietaire", "animateur") or u["profil"] == "admin"
    return d


@route("GET", r"reunions/(\d+)/tableau")
def reunion_tableau(h, u, q, x, i):
    return json.loads(charger(u, i)[0]["tableau"] or "[]")


@route("GET", r"reunions/(\d+)/presences\.csv")
def presences(h, u, q, x, i):
    r, _ = charger(u, i, True)
    f = io.StringIO()
    w = csv.writer(f, delimiter=";")
    w.writerow(["Séance", "Nom", "Compte", "Arrivée", "Départ", "Minutes"])
    sur = lambda t: "'" + t if t and t[0] in "=+-@\t\r" else t          # un nom ne doit pas être lu comme une formule par un tableur
    for p in tous("SELECT p.*,s.debut FROM presence p JOIN seance s ON s.id=p.seance_id WHERE s.reunion_id=? ORDER BY s.id,p.id", r["id"]):
        w.writerow([p["debut"], sur(p["nom"]), "invité" if p["invite"] else "interne", p["arrivee"], p["depart"] or "", round((lire_date(p["depart"]) - lire_date(p["arrivee"])).total_seconds() / 60) if p["depart"] else ""])
    return Brut(("\ufeff" + f.getvalue()).encode(), "text/csv; charset=utf-8", "presences-%s.csv" % r["code"])


# ------------------------------------------------------------------ création et invitations
def _ics(r, methode="REQUEST"):
    e = lambda t: re.sub(r"([\\;,])", r"\\\1", t or "").replace("\r", "").replace("\n", "\\n")
    z = lambda s: lire_date(s).astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    p = param()
    l = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//%s//FR" % appli.PRODUIT, "METHOD:" + methode, "BEGIN:VEVENT", "UID:%s@mcie-visio" % r["code"], "SEQUENCE:%d" % r["revision"], "DTSTAMP:" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
         "DTSTART:" + z(r["debut"]), "DTEND:" + z(ecrire_date(lire_date(r["debut"]) + dt.timedelta(minutes=r["duree"] or 60))), "SUMMARY:" + e(r["nom"]), "DESCRIPTION:" + e((r["description"] or "") + "\n\nRejoindre : " + lien(r)), "LOCATION:" + e(lien(r)), "URL:" + lien(r),
         "ORGANIZER;CN=%s:mailto:%s" % (re.sub(r'[";:,\r\n]', " ", nom_ref("utilisateur", r["proprietaire_id"]) or ""), p["smtp_de"] or p["smtp_user"] or "visio@localhost"), "STATUS:" + ("CANCELLED" if methode == "CANCEL" else "CONFIRMED"), "END:VEVENT", "END:VCALENDAR"]
    s = []
    for x in l:                                                          # lignes de 75 octets au plus (RFC 5545)
        while len(x.encode()) > 73:
            n = 73
            while len(x[:n].encode()) > 73:
                n -= 1
            s.append(x[:n])
            x = " " + x[n:]
        s.append(x)
    return "\r\n".join(s) + "\r\n"


def _joindre(rid):
    """{mail: identifiant de compte ou None} de toutes les personnes invitées."""
    r = {}
    for n in tous("SELECT * FROM invitation WHERE reunion_id=?", rid):
        if n["mail"]:
            r.setdefault(n["mail"].lower(), None)
        for c in tous("SELECT id,mail FROM utilisateur WHERE actif=1 AND (id=? OR id IN (SELECT utilisateur_id FROM membre WHERE groupe_id=?))", n["utilisateur_id"], n["groupe_id"]):
            r[(c["mail"] or "#%d" % c["id"]).lower()] = c["id"]
    return r


def prevenir(r, quoi, auteur, seulement=None):
    quand = "le %s, durée %s min" % (lire_date(r["debut"]).strftime("%d/%m/%Y à %H:%M"), r["duree"]) if r["type"] == "planifiee" else "salle permanente" if r["type"] == "permanente" else "maintenant"
    titre = {"neuf": "Invitation : %s", "change": "Réunion modifiée : %s", "annule": "Réunion annulée : %s"}[quoi] % r["nom"]
    corps = "%s\n\n%s\nOrganisateur : %s\n%s\n" % (titre, quand[0].upper() + quand[1:], nom_ref("utilisateur", r["proprietaire_id"]), "\n" + r["description"] + "\n" if r["description"] else "")
    if quoi != "annule":
        corps += "\nRejoindre la réunion : %s\n" % lien(r) + ("Cette réunion est protégée par un mot de passe, que l'organisateur vous donnera.\n" if r["mdp_hash"] else "")
    ics = _ics(r, "CANCEL" if quoi == "annule" else "REQUEST") if r["type"] == "planifiee" else None
    n = 0
    for mail, uid in _joindre(r["id"]).items():
        if seulement is not None and mail not in seulement:
            continue
        if uid and uid != auteur["id"]:
            notifier(uid, titre + (" (%s)" % quand if quoi != "annule" else ""), "reunion/%d" % r["id"])
        if not mail.startswith("#"):
            courriel.en_file(mail, titre, corps, ics)
            n += 1
    return n


def enregistrer(u, x, i=None):
    r = charger(u, i, True)[0] if i else None
    if not r and u["profil"] == "participant":
        raise Erreur("Votre profil permet de rejoindre des réunions, pas d'en créer.", 403)
    d, m = {}, maintenant()
    if "nom" in x or not r:
        d["nom"] = str(x.get("nom") or "").strip()[:150]
        if not d["nom"]:
            raise Erreur("Donnez un nom à la réunion.")
    if "description" in x:
        d["description"] = str(x["description"] or "")[:5000]
    if not r:
        d["type"] = x.get("type") if x.get("type") in ("immediate", "planifiee", "permanente") else "planifiee"
    t = r["type"] if r else d["type"]
    if t == "planifiee" and ("debut" in x or not r):
        if not x.get("debut"):
            raise Erreur("Indiquez la date et l'heure.")
        d["debut"] = ecrire_date(lire_date(x["debut"]))
        if not r and lire_date(d["debut"]) < dt.datetime.now() - dt.timedelta(hours=1):
            raise Erreur("Cette date est passée.")
        d["rappel"] = 0
    if t == "planifiee" and ("duree" in x or not r):
        d["duree"] = int(x.get("duree") or 60)
        if not 5 <= d["duree"] <= 1440:
            raise Erreur("Durée : de 5 minutes à 24 heures.")
    if "attente" in x:
        if x["attente"] not in ATTENTES:
            raise Erreur("Salle d'attente : choix invalide.")
        d["attente"] = x["attente"]
    for k in ("invites", "muet"):
        if k in x:
            d[k] = 1 if x[k] else 0
    if x.get("sans_mdp"):
        d["mdp_hash"] = None
    elif x.get("mdp"):
        if len(str(x["mdp"])) < 4:
            raise Erreur("Mot de passe de réunion : 4 caractères au minimum.")
        d["mdp_hash"] = core.hacher(str(x["mdp"])[:200])
    inv = None
    if "invitations" in x:
        inv = []
        for n in x["invitations"][:300]:
            a = 1 if n.get("animateur") else 0
            if n.get("utilisateur_id") and val("SELECT 1 FROM utilisateur WHERE id=?", int(n["utilisateur_id"])):
                inv.append(dict(utilisateur_id=int(n["utilisateur_id"]), animateur=a))
            elif n.get("groupe_id") and val("SELECT 1 FROM groupe WHERE id=?", int(n["groupe_id"])):
                inv.append(dict(groupe_id=int(n["groupe_id"]), animateur=a))
            elif n.get("mail"):
                ml = str(n["mail"]).strip().lower()
                if not re.fullmatch(r"[^\s@<>\"']+@[^\s@<>\"']+\.[^\s@<>\"']+", ml):
                    raise Erreur("Adresse e-mail invalide : %s" % ml)
                inv.append(dict(mail=ml, animateur=0))
    d["modifie"] = m
    with tx():
        avant = set(_joindre(r["id"])) if r else set()
        if r:
            modifier("reunion", r["id"], d)
        else:
            i = inserer("reunion", dict(dict(duree=60, attente="invites", invites=1), **d, code=code_neuf(), proprietaire_id=u["id"], cree=m))
        if inv is not None:
            executer("DELETE FROM invitation WHERE reunion_id=?", int(i))
            for n in inv:
                inserer("invitation", dict(n, reunion_id=int(i)))
        change = r and any(k in d and d[k] != r[k] for k in ("nom", "debut", "duree"))
        if change:
            executer("UPDATE reunion SET revision=revision+1 WHERE id=?", int(i))
        n = un("SELECT * FROM reunion WHERE id=?", int(i))
        apres = set(_joindre(int(i)))
        if x.get("prevenir", True) and not n["annulee"]:
            if not r:
                prevenir(n, "neuf", u)
            else:
                prevenir(n, "neuf", u, apres - avant)
                if change:
                    prevenir(n, "change", u, apres & avant)
    journal(u, "modification" if r else "création", "reunion", int(i), n["nom"])
    return n


@route("POST", "reunions")
def r_creer(h, u, q, x):
    r = enregistrer(u, x)
    return dict(id=r["id"], code=r["code"])


@route("PUT", r"reunions/(\d+)")
def r_maj(h, u, q, x, i):
    return dict(id=enregistrer(u, x, i)["id"])


@route("POST", r"reunions/(\d+)/annuler")
def r_annuler(h, u, q, x, i):
    r, _ = charger(u, i, True)
    if r["type"] != "planifiee" or r["annulee"]:
        raise Erreur("Cette réunion ne peut pas être annulée.")
    with tx():
        executer("UPDATE reunion SET annulee=1,revision=revision+1 WHERE id=?", r["id"])
        prevenir(un("SELECT * FROM reunion WHERE id=?", r["id"]), "annule", u)
    journal(u, "annulation", "reunion", r["id"], r["nom"])
    return dict(ok=True)


@route("DELETE", r"reunions/(\d+)")
def r_suppr(h, u, q, x, i):
    r, ro = charger(u, i, True)
    if ro != "proprietaire" and u["profil"] != "admin":
        raise Erreur("Seul l'organisateur peut supprimer la réunion.", 403)
    if direct.en_cours().get(r["id"]):
        raise Erreur("Une séance est en cours : terminez-la d'abord.")
    supprimer(r)
    journal(u, "suppression", "reunion", r["id"], r["nom"])
    return dict(ok=True)


def supprimer(r):
    fs = [p["jeton"] for p in tous("SELECT jeton FROM partage WHERE reunion_id=?", r["id"])]
    with tx():
        executer("DELETE FROM presence WHERE seance_id IN (SELECT id FROM seance WHERE reunion_id=?)", r["id"])
        for t in ("invitation", "seance", "message", "sondage", "partage"):
            executer("DELETE FROM %s WHERE reunion_id=?" % t, r["id"])
        executer("DELETE FROM reunion WHERE id=?", r["id"])
    for j in fs:
        (PARTAGES() / j).unlink(missing_ok=True)


# ------------------------------------------------------------------ rejoindre (comptes et invités)
def par_code(c):
    r = un("SELECT * FROM reunion WHERE code=?", str(c).lower())
    if not r or r["annulee"]:
        raise Erreur("Cette réunion n'existe pas, ou elle a été annulée.", 404)
    return r


@route("GET", r"salle/([a-z-]{5,20})", public=True)
def salle_info(h, u, q, x, c):
    u = h.identifier()
    r = par_code(c)
    ro = role(u, r) or ("animateur" if u and u["profil"] == "admin" else None)
    if not u and not (r["invites"] and param("invites_actifs")):
        return dict(nom="", compte=False, interdit=True, organisation=param("organisation"))
    return dict(nom=r["nom"], organisation=param("organisation"), type=r["type"], debut=r["debut"], duree=r["duree"], compte=bool(u), moi=nom_de(u) if u else "", mdp=bool(r["mdp_hash"]) and not ro, attente=not ro and (r["attente"] == "tous" or r["attente"] == "invites" and not u), present=direct.en_cours().get(r["id"], 0), maxi=direct.maximum(), produit=appli.PRODUIT)


@route("POST", r"salle/([a-z-]{5,20})", public=True)
def salle_entrer(h, u, q, x, c):
    u = h.identifier()
    cles = [("visio:" + h.ip, 30)]
    if server._bloque(cles):
        raise Erreur("Trop d'essais. Réessayez dans 15 minutes.", 429)
    try:
        r = par_code(c)
    except Erreur:
        server._echec(cles)
        raise
    ro = role(u, r)
    if not u and not (r["invites"] and param("invites_actifs")):
        raise Erreur("Connectez-vous : cette réunion n'accepte pas d'invités.", 403)
    if r["mdp_hash"] and not ro and not core.verifier_mdp(str(x.get("mdp") or ""), r["mdp_hash"]):
        server._echec(cles)
        raise Erreur("Mot de passe de la réunion incorrect.", 403)
    nom = nom_de(u) if u else re.sub(r"[\x00-\x1f]", " ", str(x.get("nom") or "")).strip()[:60]
    if not nom:
        raise Erreur("Indiquez votre nom.")
    return dict(ticket=direct.ticket(r, nom, u["id"] if u else None, ro in ("proprietaire", "animateur") or bool(u and u["profil"] == "admin")))


# ------------------------------------------------------------------ fichiers partagés dans le tchat
def PARTAGES():
    d = core.DATA / "partages"
    d.mkdir(exist_ok=True)
    return d


def deposer(h, m, q):
    """POST /partage?code=…&nom=… : réservé aux participants présents (jeton remis à l'entrée)."""
    r = par_code(q.get("code") or "")
    zp = direct.personne_par_jeton(r["id"], h.headers.get("X-Participant") or "")
    if h.command != "POST" or not zp:
        h.close_connection = True
        return h.envoyer(403, dict(erreur="Vous n'êtes pas dans la réunion."))
    corps = h.corps_recu(int(param("taille_max_mo")) * 1048576)
    nom = re.sub(r"[\\/\x00-\x1f]", "_", q.get("nom") or "fichier").strip()[:150] or "fichier"
    if not corps:
        raise Erreur("Fichier vide.")
    j = secrets.token_urlsafe(24)
    (PARTAGES() / j).write_bytes(corps)
    inserer("partage", dict(jeton=j, reunion_id=r["id"], nom=nom, taille=len(corps), date=maintenant()))
    z, p = zp
    f = dict(jeton=j, nom=nom, taille=len(corps))
    inserer("message", dict(reunion_id=r["id"], seance_id=z.seance, auteur_id=p.uid, nom=p.nom, date=maintenant(), texte="", fichier=json.dumps(f)))
    with direct.V:
        z.tous("chat", de=p.id, nom=p.nom, texte="", date=maintenant(), fichier=f)
    return h.envoyer(200, dict(ok=True))


def telecharger(h, m, q):
    p = un("SELECT * FROM partage WHERE jeton=?", m.group(1))
    f = PARTAGES() / m.group(1)
    if not p or not f.is_file():
        return h.envoyer(404, "Ce fichier n'est plus disponible.".encode(), "text/plain; charset=utf-8")
    return h.envoyer_fichier(f, "application/octet-stream", p["nom"])


S.CHEMINS += [(re.compile(r"^/partage$"), deposer), (re.compile(r"^/partage/([\w-]{20,60})$"), telecharger)]


# ------------------------------------------------------------------ tâches, recherche, diagnostic
def rappels():
    n, m = param("rappel_minutes"), dt.datetime.now()
    if not n:
        return "désactivés"
    k = 0
    for r in tous("SELECT * FROM reunion WHERE type='planifiee' AND annulee=0 AND rappel=0 AND debut>? AND debut<=?", ecrire_date(m), ecrire_date(m + dt.timedelta(minutes=n))):
        executer("UPDATE reunion SET rappel=1 WHERE id=?", r["id"])
        for uid in {x for x in _joindre(r["id"]).values() if x} | {r["proprietaire_id"]}:
            notifier(uid, "« %s » commence à %s" % (r["nom"], lire_date(r["debut"]).strftime("%H:%M")), "r/" + r["code"])
            k += 1
    return "%d envoyé(s)" % k


def menage():
    lim = ecrire_date(dt.datetime.now() - dt.timedelta(days=int(param("fichiers_jours"))))
    for p in tous("SELECT * FROM partage WHERE date<?", lim):
        (PARTAGES() / p["jeton"]).unlink(missing_ok=True)
        executer("DELETE FROM partage WHERE id=?", p["id"])
    n = 0
    if param("conserver_mois"):
        lim = ecrire_date(dt.datetime.now() - dt.timedelta(days=30 * int(param("conserver_mois"))))
        for r in tous("SELECT * FROM reunion WHERE type<>'permanente' AND coalesce(debut,cree)<? AND coalesce((SELECT max(debut) FROM seance s WHERE s.reunion_id=reunion.id),'')<?", lim, lim):
            supprimer(r)
            n += 1
        executer("DELETE FROM presence WHERE seance_id IN (SELECT id FROM seance WHERE debut<?)", lim)
        for t in ("message", "sondage"):
            executer("DELETE FROM %s WHERE seance_id IN (SELECT id FROM seance WHERE debut<?)" % t, lim)
        executer("DELETE FROM seance WHERE debut<?", lim)
    return "%d ancienne(s) réunion(s) effacée(s)" % n


S.TACHES += [("Rappels de réunion", 30, rappels), ("Anciennes réunions et fichiers", 3600, menage)]
S.MOI.append(lambda u: dict(cree=u["profil"] != "participant", maxi=direct.maximum()))
S.RECHERCHES.append(lambda u, t: [dict(url="reunion/%d" % r["id"], nom=r["nom"], type="Réunion", plus=r["debut"] or "") for r in reunions(None, u, dict(q=t, vue="salles"), None) + reunions(None, u, dict(q=t), None) + reunions(None, u, dict(q=t, vue="passees"), None)][:50])


def tester_relais(hote="127.0.0.1", port=None):
    """Demande STUN simple : le relais répond-il ?"""
    ident = secrets.token_bytes(12)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(1)
    try:
        s.sendto(b"\x00\x01\x00\x00\x21\x12\xa4\x42" + ident, (hote, int(port or param("turn_port"))))
        return s.recvfrom(512)[0][8:20] == ident
    except OSError:
        return False
    finally:
        s.close()


def _diag():
    if param("turn_actif") and not param("turn_hote"):
        yield bool(direct.secret_turn()), "secret du relais lisible"
        yield tester_relais(), "relais vidéo (coturn) sur le port %s" % param("turn_port")


appli.DIAGNOSTIC.append(_diag)


@route("GET", "relais")
def relais(h, u, q, x):
    server.admin(u)
    return dict(ok=tester_relais(param("turn_hote") or "127.0.0.1"), secret=bool(direct.secret_turn()))


_ = urllib.parse
