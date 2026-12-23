# -*- coding: utf-8 -*-
"""MCIE ITSM : serveur web (HTTPS), API et accès des agents d'inventaire."""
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

from . import PRODUIT, VERSION, annuaire, core, courriel, documents, inventaire, itil, objets, planifie, stats
from . import schema as S
from .core import Erreur, executer, inserer, journal, maintenant, modifier, nom_de, param, tous, un, val

ROUTES = []
ECHECS, VERROU = {}, threading.Lock()
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg"}
CORPS_MAX = 80 * 1048576


def route(methode, motif, public=False):
    def f(g):
        ROUTES.append((methode, re.compile("^/api/" + motif + "$"), g, public))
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
    return dict(produit=PRODUIT, version=VERSION, organisation=p["organisation"], accueil=p["accueil"], annuaire=bool(p["ldap_actif"]))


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
    h.cookies.append("mcie_itsm=%s; Path=/; HttpOnly; SameSite=Lax%s" % (j, "; Secure" if h.server.https else ""))
    journal(dict(ok, _ip=h.ip), "connexion", "utilisateur", ok["id"])
    return dict(ok=True)


@route("POST", "deconnexion")
def deconnexion(h, u, q, x):
    executer("DELETE FROM session WHERE jeton=?", u.get("_session") or "")
    h.cookies.append("mcie_itsm=; Path=/; Max-Age=0; HttpOnly")
    return dict(ok=True)


def _objets_pour(u):
    r = {}
    for k, o in S.OBJETS.items():
        if objets.peut(u, o):
            r[k] = dict(cle=k, lib=o["lib"], libs=o["libs"], champs=o["champs"], groupe=o["groupe"], ecrire=objets.peut(u, o, True), corbeille=bool(o.get("corbeille")), docs=bool(o.get("docs")),
                        tri=o["tri"], titre=o["titre"])
    return r


@route("GET", "moi")
def moi(h, u, q, x):
    p = param()
    return dict(id=u["id"], login=u["login"], nom=nom_de(u), mail=u["mail"], profil=u["profil"], profil_lib=S.PROFILS[u["profil"]], csrf=u["_csrf"], source=u["source"], totp=bool(u["totp_actif"]),
                doit_changer=bool(u["doit_changer"]) and u["source"] != "annuaire", staff=itil.staff(u), agit=itil.agit(u), chef=u["profil"] in S.CHEFS, admin=u["profil"] == "admin", prefs=json.loads(u["prefs"] or "{}"),
                version=VERSION, organisation=p["organisation"], accueil=p["accueil"], satisfaction=bool(p["satisfaction"]), objets=_objets_pour(u),
                itil={k: dict(lib=v["lib"], libs=v["libs"], statuts=v["statuts"]) for k, v in S.ITIL.items()}, priorites=S.PRIORITES, sources=S.SOURCES, compteurs=stats.compteurs(u))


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
        return dict(secret=s, uri="otpauth://totp/%s:%s?secret=%s&issuer=%s" % (urllib.parse.quote(PRODUIT), urllib.parse.quote(u["login"]), s, urllib.parse.quote(PRODUIT)))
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
    return Brut(objets.exporter(u, cle, q).encode("utf-8"), "text/csv; charset=utf-8", "mcie-itsm-%s-%s.csv" % (cle, time.strftime("%Y%m%d")))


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
    s = {}
    if o["table"] == "actif":
        s["genre"] = d["genre"]
        s["tickets"] = tous("SELECT t.id,t.genre,t.titre,t.statut,t.priorite,t.ouvert FROM itil t JOIN itil_actif x ON x.itil_id=t.id WHERE x.actif_id=? AND t.supprime=0 ORDER BY t.id DESC LIMIT 100", i)
        s["relations"] = tous("""SELECT r.id rid,r.type,'vers' sens,a.id,a.nom,a.genre,a.serie FROM relation r JOIN actif a ON a.id=r.b WHERE r.a=? AND a.supprime=0 UNION ALL
                                 SELECT r.id,r.type,'depuis',a.id,a.nom,a.genre,a.serie FROM relation r JOIN actif a ON a.id=r.a WHERE r.b=? AND a.supprime=0""", i, i)
        s["impact"] = _impact(i)
        s["logiciels"] = tous("SELECT n.id,n.logiciel_id,l.nom,n.version,n.date,n.auto,l.interdit FROM installation n JOIN logiciel l ON l.id=n.logiciel_id WHERE n.actif_id=? ORDER BY sansaccent(l.nom)", i)
        s["reservations"] = [dict(r, qui=objets.nom_ref("utilisateur", r["utilisateur_id"])) for r in tous("SELECT * FROM reservation WHERE actif_id=? AND fin>=? ORDER BY debut LIMIT 20", i, maintenant())]
        s["agent"] = un("SELECT deviceid,version,etiquette,contact,inventaire,ip FROM agent WHERE actif_id=? ORDER BY contact DESC", i)
        inv = val("SELECT inventaire_auto FROM actif WHERE id=?", i)
        s["inventaire"] = (json.loads(inv) or {}).get("detail") if inv else None
    elif cle == "logiciel":
        s["postes"] = tous("SELECT a.id,a.genre,a.nom,n.version FROM installation n JOIN actif a ON a.id=n.actif_id WHERE n.logiciel_id=? AND a.supprime=0 ORDER BY sansaccent(a.nom) LIMIT 1000", i)
        s["licences"] = tous("SELECT id,nom,type,nombre,expiration FROM licence WHERE logiciel_id=?", i)
    elif cle == "licence" and d["logiciel_id"]:
        s["postes"] = tous("SELECT DISTINCT a.id,a.genre,a.nom,n.version FROM installation n JOIN actif a ON a.id=n.actif_id WHERE n.logiciel_id=? AND a.supprime=0 ORDER BY sansaccent(a.nom) LIMIT 1000", d["logiciel_id"])
    elif cle == "contrat":
        s["postes"] = tous("SELECT id,genre,nom,serie version FROM actif WHERE contrat_id=? AND supprime=0 ORDER BY nom LIMIT 500", i)
    elif cle == "fournisseur":
        s["contacts"] = tous("SELECT id,nom,prenom,fonction,telephone,mail FROM contact WHERE fournisseur_id=?", i)
        s["contrats"] = tous("SELECT id,nom,type,fin FROM contrat WHERE fournisseur_id=?", i)
    elif cle == "budget":
        dep = {"Matériel": val("SELECT coalesce(sum(valeur),0) FROM actif WHERE budget_id=? AND supprime=0", i), "Licences": val("SELECT coalesce(sum(cout),0) FROM licence WHERE budget_id=?", i),
               "Contrats": val("SELECT coalesce(sum(cout),0) FROM contrat WHERE budget_id=?", i)}
        s["depenses"] = dep
    elif cle == "projet":
        s["taches"] = [dict(t, utilisateur_id_lib=objets.nom_ref("utilisateur", t["utilisateur_id"])) for t in tous("SELECT * FROM projet_tache WHERE projet_id=? ORDER BY coalesce(debut,'9'), id", i)]
    elif cle == "groupe":
        s["membres"] = tous("SELECT u.id,u.login,u.nom,u.prenom,u.profil FROM membre m JOIN utilisateur u ON u.id=m.utilisateur_id WHERE m.groupe_id=? ORDER BY sansaccent(u.nom)", i)
    elif cle == "utilisateur":
        s["groupes"] = tous("SELECT g.id,g.nom FROM membre m JOIN groupe g ON g.id=m.groupe_id WHERE m.utilisateur_id=?", i)
        s["materiel"] = tous("SELECT id,genre,nom,serie version FROM actif WHERE utilisateur_id=? AND supprime=0", i)
        s["tickets"] = tous("SELECT DISTINCT t.id,t.genre,t.titre,t.statut,t.priorite,t.ouvert FROM itil t JOIN itil_acteur x ON x.itil_id=t.id AND x.role='demandeur' WHERE x.utilisateur_id=? AND t.supprime=0 ORDER BY t.id DESC LIMIT 50", i)
        s["totp"] = bool(val("SELECT totp_actif FROM utilisateur WHERE id=?", i))
    if o.get("docs"):
        s["documents"] = documents.liste(u, cle, i)
    if o.get("journal"):
        s["historique"] = tous("SELECT date,auteur,action,detail FROM journal WHERE objet IN (%s) AND objet_id=? ORDER BY id DESC LIMIT 100" % (",".join("'%s'" % g for g in S.GENRES) + ",'actif'" if o["table"] == "actif" else "'%s'" % cle), i)
    d["_plus"] = s
    return d


def _impact(i):
    """Matériels touchés si celui-ci tombe en panne (relations « dépend de » et « connecté à », en cascade)."""
    vus, file, r = {i}, [(i, 0)], []
    while file and len(r) < 200:
        x, n = file.pop(0)
        for a in tous("""SELECT a.id,a.nom,a.genre FROM relation r JOIN actif a ON a.id=r.a WHERE r.b=? AND r.type IN ('depend','heberge') AND a.supprime=0""", x):
            if a["id"] not in vus:
                vus.add(a["id"])
                r.append(dict(a, niveau=n + 1))
                file.append((a["id"], n + 1))
    return r


@route("PUT", r"o/(\w+)/(\d+)")
def o_maj(h, u, q, x, cle, i):
    return dict(id=objets.enregistrer(u, cle, x, int(i)))


@route("DELETE", r"o/(\w+)/(\d+)")
def o_suppr(h, u, q, x, cle, i):
    return dict(message=objets.supprimer(u, cle, int(i)))


@route("POST", r"o/(\w+)/(\d+)/(\w+)")
def o_action(h, u, q, x, cle, i, a):
    i, o = int(i), objets.objet(cle)
    objets.exiger(u, o, True)
    objets.lire(u, cle, i)
    if a == "restaurer" and o.get("corbeille"):
        objets.restaurer(u, cle, i)
    elif a == "relation" and o["table"] == "actif":
        if x.get("retirer"):
            executer("DELETE FROM relation WHERE id=? AND (a=? OR b=?)", int(x["retirer"]), i, i)
        else:
            b, typ = objets._convertir(dict(type="ref", vers="actif", lib="Matériel"), x.get("vers")), x.get("type")
            if typ not in ("connecte", "depend", "heberge") or not b or b == i:
                raise Erreur("Choisissez un autre matériel et le type de relation.")
            executer("INSERT OR IGNORE INTO relation(a,b,type) VALUES(?,?,?)", i, b, typ)
        journal(u, "relation modifiée", cle, i, x.get("type") or "retirée")
    elif a == "logiciel" and o["table"] == "actif":
        if x.get("retirer"):
            executer("DELETE FROM installation WHERE id=? AND actif_id=?", int(x["retirer"]), i)
        else:
            inserer("installation", dict(actif_id=i, logiciel_id=objets._convertir(dict(type="ref", vers="logiciel", lib="Logiciel"), x.get("vers")) or 0, version=str(x.get("version") or "")[:100], date=maintenant()[:10], auto=0))
    elif a == "membre" and cle == "groupe":
        m = objets._convertir(dict(type="ref", vers="utilisateur", lib="Utilisateur"), x.get("utilisateur_id"))
        executer("DELETE FROM membre WHERE groupe_id=? AND utilisateur_id=?" if x.get("retirer") else "INSERT OR IGNORE INTO membre VALUES(?,?)", i, m)
        journal(u, "membre retiré" if x.get("retirer") else "membre ajouté", cle, i, objets.nom_ref("utilisateur", m))
    elif a == "stock" and cle == "consommable":
        n = int(x.get("n") or 0)
        s = (val("SELECT stock FROM consommable WHERE id=?", i) or 0) + n
        if s < 0:
            raise Erreur("Stock insuffisant.")
        modifier("consommable", i, dict(stock=s, modifie=maintenant()))
        journal(u, "entrée en stock" if n > 0 else "sortie de stock", cle, i, "%+d → %d%s" % (n, s, " · " + str(x["motif"])[:200] if x.get("motif") else ""))
    elif a == "sans2fa" and cle == "utilisateur":
        modifier("utilisateur", i, dict(totp=None, totp_actif=0))
        journal(u, "double authentification retirée", cle, i)
    else:
        raise Erreur("Action inconnue.", 404)
    return dict(ok=True)


# ------------------------------------------------------------------ tickets, problèmes, changements
@route("GET", r"itil/(\w+)")
def t_liste(h, u, q, x, genre):
    return itil.lister(u, genre, q)


@route("GET", r"itil/(\w+)/csv")
def t_csv(h, u, q, x, genre):
    import csv
    import io
    r = itil.lister(u, genre, dict(q, taille=100000, page=1, _export=1))["lignes"]
    s = io.StringIO()
    w = csv.writer(s, delimiter=";", lineterminator="\r\n")
    w.writerow(["N°", "Titre", "Type", "Statut", "Priorité", "Urgence", "Impact", "Catégorie", "Demandeurs", "Attribué à", "Ouvert le", "Pris en charge le", "Échéance", "Résolu le", "Clos le", "En retard", "Satisfaction"])
    for t in r:
        w.writerow([objets._cellule(v) for v in (t["id"], t["titre"], t["type"], itil.lib_statut(genre, t["statut"]), S.PRIORITES.get(t["priorite"]), S.PRIORITES.get(t["urgence"]), S.PRIORITES.get(t["impact"]), t["categorie_id_lib"],
                    ", ".join(t["demandeurs"]), ", ".join(t["attribues"]), t["ouvert"], t["pris"], t["ttr"], t["resolu"], t["clos"], "Oui" if t["retard"] else "Non", t["note"])])
    return Brut(("\ufeff" + s.getvalue()).encode("utf-8"), "text/csv; charset=utf-8", "mcie-itsm-%ss-%s.csv" % (genre, time.strftime("%Y%m%d")))


@route("GET", r"itil/(\w+)/(\d+)")
def t_lire(h, u, q, x, genre, i):
    itil.charger(u, int(i), genre)
    return itil.detail(u, int(i))


@route("POST", r"itil/(\w+)")
def t_creer(h, u, q, x, genre):
    x.pop("_catalogue_id", None)
    return dict(id=itil.creer(u, genre, x, source="api" if u.get("_api") and not x.get("source") else None))


@route("PUT", r"itil/(\w+)/(\d+)")
def t_maj(h, u, q, x, genre, i):
    itil.charger(u, int(i), genre)
    itil.maj(u, int(i), x)
    return dict(ok=True)


@route("DELETE", r"itil/(\w+)/(\d+)")
def t_suppr(h, u, q, x, genre, i):
    itil.charger(u, int(i), genre)
    itil.corbeille(u, int(i), definitif=q.get("definitif") == "1")
    return dict(ok=True)


@route("POST", r"itil/(\w+)/(\d+)/(\w+)")
def t_action(h, u, q, x, genre, i, a):
    i = int(i)
    itil.charger(u, i, genre)
    if a == "evenement":
        return dict(id=itil.evenement(u, i, x))
    if a == "acteur":
        itil.acteur(u, i, x.get("role"), x.get("utilisateur_id"), x.get("groupe_id"), bool(x.get("retirer")))
    elif a == "solution":
        itil.repondre_solution(u, i, bool(x.get("accepte")), x.get("texte") or "")
    elif a == "rouvrir":
        itil.rouvrir(u, i, x.get("texte"))
    elif a == "noter":
        itil.noter(u, i, x.get("note"), x.get("texte"))
    elif a == "validation":
        itil.demander_validation(u, i, x.get("cible_id"), x.get("texte"))
    elif a == "lien":
        itil.lier(u, i, int(x.get("id") or 0), bool(x.get("retirer")))
    elif a == "actif":
        itil.lier_actif(u, i, x.get("actif_id"), bool(x.get("retirer")))
    elif a == "restaurer":
        itil.corbeille(u, i, restaurer=True)
    elif a == "article" and itil.agit(u):
        t = itil.charger(u, i)
        s = val("SELECT contenu FROM itil_evt WHERE itil_id=? AND nature='solution' ORDER BY id DESC LIMIT 1", i) or ""
        return dict(id=objets.enregistrer(u, "kb_article", dict(nom=t["titre"], categorie_id=t["categorie_id"], contenu="## Problème\n%s\n\n## Solution\n%s" % (t["contenu"] or "", s), faq=0)))
    else:
        raise Erreur("Action inconnue.", 404)
    return dict(ok=True)


@route("PUT", r"evenement/(\d+)")
def e_maj(h, u, q, x, n):
    itil.modifier_evenement(u, int(n), x)
    return dict(ok=True)


@route("POST", r"validation/(\d+)")
def e_valider(h, u, q, x, n):
    itil.valider(u, int(n), bool(x.get("accord")), x.get("texte"))
    return dict(ok=True)


# ------------------------------------------------------------------ libre-service
@route("GET", "catalogue")
def cat_liste(h, u, q, x):
    return [dict(id=c["id"], nom=c["nom"], description=c["description"], rubrique=c["rubrique"] or "Autres demandes", validation=bool(c["validation"]), type=c["type"], questions=objets.lire_questions(c["questions"]))
            for c in tous("SELECT * FROM catalogue WHERE actif=1 ORDER BY ordre, id")]


@route("POST", r"catalogue/(\d+)")
def cat_commander(h, u, q, x, i):
    return dict(id=itil.commander(u, int(i), x))


@route("GET", "faq")
def faq(h, u, q, x):
    return stats.faq(u, q.get("q") or "", q.get("cat"))


@route("GET", r"faq/(\d+)")
def faq_lire(h, u, q, x, i):
    a = un("SELECT k.*,c.nom categorie FROM kb_article k LEFT JOIN categorie c ON c.id=k.categorie_id WHERE k.id=?", int(i))
    if not a or not (a["faq"] or itil.staff(u)):
        raise Erreur("Article introuvable.", 404)
    executer("UPDATE kb_article SET vues=coalesce(vues,0)+1 WHERE id=?", int(i))
    a["documents"] = documents.liste(u, "kb_article", int(i))
    return a


@route("GET", "tableau")
def tableau(h, u, q, x):
    return stats.tableau(u)


@route("GET", "compteurs")
def compteurs(h, u, q, x):
    return stats.compteurs(u)


@route("GET", "statistiques")
def statistiques(h, u, q, x):
    return stats.statistiques(u, q)


@route("GET", "planning")
def planning(h, u, q, x):
    return stats.planning(u, q)


@route("GET", "recherche")
def recherche(h, u, q, x):
    return stats.recherche(u, q.get("q"))


@route("GET", "notifs")
def notifs(h, u, q, x):
    return tous("SELECT n.*,t.genre FROM notif n LEFT JOIN itil t ON t.id=n.itil_id WHERE n.utilisateur_id=? ORDER BY n.id DESC LIMIT 40", u["id"])


@route("POST", "notifs")
def notifs_lues(h, u, q, x):
    executer("UPDATE notif SET lu=1 WHERE utilisateur_id=?", u["id"])
    return dict(ok=True)


# ------------------------------------------------------------------ documents
@route("POST", "document")
def doc_ajouter(h, u, q, x):
    return dict(id=documents.ajouter(u, q.get("objet") or "", int(q.get("id") or 0), q.get("nom"), x, q.get("prive") == "1" and itil.staff(u)))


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
    for k in ("ldap_uri", "smtp_hote", "imap_hote"):       # un mot de passe enregistré n'est pas envoyé à un autre serveur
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
    if a == "imap":
        r = courriel.relever()
        return dict(message="%d message(s) relevé(s). %s" % (len(r), " ; ".join(r[:10])) if param("imap_actif") else "La relève n'est pas activée.")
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
    if a == "agent_suppr":
        executer("DELETE FROM agent WHERE id=?", int(x.get("id") or 0))
        return dict(ok=True)
    if a == "renvoyer":
        executer("UPDATE courriel SET etat='attente', essais=0, prochain=0 WHERE etat='erreur'")
        return dict(ok=True)
    raise Erreur("Action inconnue.", 404)


@route("GET", r"admin/(\w+)")
def a_lire(h, u, q, x, a):
    if a == "agents" and u["profil"] in S.STAFF:
        return tous("SELECT g.*,a.nom,a.genre FROM agent g LEFT JOIN actif a ON a.id=g.actif_id ORDER BY g.contact DESC LIMIT 2000")
    if a == "journal" and u["profil"] in S.CHEFS:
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
        return dict(version=VERSION, python=sys.version.split()[0], base=os.path.getsize(core.BASE), documents=val("SELECT coalesce(sum(taille),0) FROM document"), disque_libre=d.free, disque_total=d.total, taches=planifie.ETAT, donnees=str(core.DATA),
                    courriels={r["etat"]: r["n"] for r in tous("SELECT etat,count(*) n FROM courriel GROUP BY etat")}, sauvegardes=core.sauvegardes(),
                    nombres={k: val("SELECT count(*) FROM " + t) for k, t in (("Tickets", "itil"), ("Matériels", "actif"), ("Logiciels", "logiciel"), ("Utilisateurs", "utilisateur"), ("Documents", "document"))})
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
    server_version, sys_version = "MCIE-ITSM", ""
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
            if chemin.rstrip("/").lower() in ("/inventory", "/front/inventory.php", "/marketplace/glpiinventory", "/plugins/glpiinventory", "/plugins/fusioninventory"):
                return self.agent()
            if chemin.startswith("/api/"):
                return self.api(chemin, {k: v[-1] for k, v in urllib.parse.parse_qs(url.query, keep_blank_values=True).items()})
            if self.command == "POST" and chemin in ("/", "/index.php"):       # agent configuré avec la racine du site
                return self.agent()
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
            self.envoyer(500, {"erreur": "Erreur interne. Le détail est dans le journal : sudo journalctl -u mcie-itsm"})

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = traiter

    def fichier(self, chemin):
        nom = "index.html" if chemin == "/" else chemin.lstrip("/")
        f = core.WEB / nom
        if not re.fullmatch(r"[\w-]+\.(html|css|js|svg|png|jpg)", nom) or not f.is_file():
            return self.envoyer(404, b"Page introuvable", "text/plain; charset=utf-8")
        self.envoyer(200, f.read_bytes(), TYPES[f.suffix], (
            ("Cache-Control", "no-cache"),
            ("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")))

    def agent(self):
        plus = [("Cache-Control", "no-store")]
        rid = self.headers.get("GLPI-Request-ID")
        if rid and re.fullmatch(r"[0-9A-Fa-f]{8}", rid):
            plus.append(("GLPI-Request-ID", rid))
        try:
            brut = self.corps_recu(inventaire.MAX)
            inventaire.autorise(self.ip, self.headers.get("Authorization"))
            if self.command != "POST":
                raise Erreur("Method not allowed", 405)
            self.envoyer(200, inventaire.repondre(brut, self.headers.get("Content-Type"), self.ip, self.headers.get("GLPI-Agent-ID")), "application/json", plus)
        except Erreur as e:
            if e.code == 401:
                plus.append(("WWW-Authenticate", 'Basic realm="MCIE ITSM"'))
            self.envoyer(e.code, {"status": "error", "message": str(e), "expiration": 24}, "application/json", plus)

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
        m = re.search(r"(?:^|;\s*)mcie_itsm=([\w-]+)", self.headers.get("Cookie") or "")
        u = core.lire_session(m.group(1)) if m else None
        if u:
            u["_ip"] = self.ip
        return u

    def api(self, chemin, q):
        brut = self.corps_recu(CORPS_MAX)
        for methode, motif, f, public in ROUTES:
            m = motif.match(chemin)
            if not m or methode != self.command:
                continue
            u = None if public else self.identifier()
            if not public and not u:
                raise Erreur("Session expirée : reconnectez-vous.", 401)
            if methode != "GET" and not public and not u.get("_api") and not secrets.compare_digest((self.headers.get("X-MCIE-Jeton") or "").encode(), u["_csrf"].encode()):
                raise Erreur("Jeton de sécurité absent : rechargez la page.", 403)
            if public and methode != "GET" and "json" not in (self.headers.get("Content-Type") or ""):
                raise Erreur("Requête refusée.", 403)
            if u and u["doit_changer"] and u["source"] != "annuaire" and not u.get("_api") and f not in (moi, moi_maj, deconnexion):
                raise Erreur("Changez d'abord votre mot de passe.", 403)
            if f is doc_ajouter:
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
            if isinstance(r, Brut):
                nom = urllib.parse.quote(r.nom or "fichier")
                return self.envoyer(200, r.corps, r.type, (("Content-Disposition", "%s; filename*=UTF-8''%s" % ("inline" if r.inline else "attachment", nom)), ("Cache-Control", "private, no-store"),
                                                           *((("Content-Security-Policy", "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src 'self'"),) if r.type != "application/pdf" else ())))
            return self.envoyer(200, r, plus=(("Cache-Control", "no-store"),))
        raise Erreur("Adresse inconnue.", 404)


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
    print("%s %s : http%s://%s:%s/" % (PRODUIT, VERSION, "s" if srv.https else "", c["ecoute"], c["port"]), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
