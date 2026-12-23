# -*- coding: utf-8 -*-
"""MCIE Supervision : pages, historique, cartes, rapports, réception des agents."""
import datetime as dt
import hashlib
import hmac
import json
import re
import secrets
import time
from pathlib import Path

import appli
from mcsocle import core
from mcsocle import registre as S
from mcsocle.core import Erreur, ecrire_date, executer, inserer, journal, lire_date, maintenant, modifier, param, tous, tx, un, val
from mcsocle.objets import nom_ref
from mcsocle.server import route

from . import moteur, sondes
from .schema import CONF, GRAVITES, OPER, RECUES

AGENTS = Path(__file__).resolve().parent.parent / "agents"
UNPB = "p.fin IS NULL"


def exiger(u, profils):
    if u["profil"] not in profils:
        raise Erreur("Accès refusé avec votre profil.", 403)


# ------------------------------------------------------------------ règles des objets
def _element(u, d, donnees, avant, i):
    h, m = d.get("hote_id", avant.get("hote_id")), d.get("modele_id", avant.get("modele_id"))
    if bool(h) == bool(m):
        raise Erreur("Choisissez un hôte ou un modèle, pas les deux.")
    if i and avant.get("origine_id") and any(k in d and (d[k] or None) != (avant.get(k) or None) for k in ("sonde", "cible", "option")):
        raise Erreur("Cet élément vient d'un modèle : modifiez le modèle.")
    s, c_ = d.get("sonde", avant.get("sonde")), (d.get("cible", avant.get("cible")) or "").strip()
    if s == "ping" and c_ not in ("etat", "temps", "perte"):
        raise Erreur("Ping : indiquez etat, temps ou perte.")
    if s == "tcp" and not re.fullmatch(r"([\w.\-{}]+:)?\d{1,5}", c_):
        raise Erreur("Port TCP : indiquez un numéro de port.")
    if s == "http" and not re.match(r"https?://", c_):
        raise Erreur("Site web : l'adresse commence par https:// ou http://")
    if s == "snmp" and not re.fullmatch(r"\.?\d+(\.\d+)+", c_):
        raise Erreur("SNMP : indiquez un OID numérique, ex. 1.3.6.1.2.1.1.3.0")
    if s in ("zabbix", "trappe", "agent") and not c_:
        raise Erreur("Indiquez la clé.")
    it = d.get("intervalle", avant.get("intervalle"))
    if it is not None and not 10 <= it <= 86400:
        raise Erreur("Intervalle : de 10 secondes à 24 heures (86400).")
    if i:
        d["prochain"] = 0


def _declencheur(u, d, donnees, avant, i):
    f = d.get("fonction", avant.get("fonction"))
    s = str(d.get("seuil", avant.get("seuil")) or "")
    if f in ("contient", "sans"):
        if not s:
            raise Erreur("Indiquez le texte recherché.")
    elif f != "change":
        for k, lib in (("seuil", "Seuil"), ("retour", "Seuil de rétablissement")):
            v = d.get(k, avant.get(k))
            if v not in (None, "") and not re.fullmatch(r"-?\d+([.,]\d+)?", str(v)) or (k == "seuil" and v in (None, "")):
                raise Erreur("« %s » : nombre attendu." % lib)


def _apres_modele(u, i, d, avant):
    m = val("SELECT modele_id FROM element WHERE id=?", i)
    if m:
        moteur.propager(m)


def _apres_declencheur(u, i, d, avant):
    m = val("SELECT e.modele_id FROM declencheur d JOIN element e ON e.id=d.element_id WHERE d.id=?", i)
    if m:
        moteur.propager(m)
    if d.get("actif") == 0:
        executer("UPDATE probleme SET fin=? WHERE declencheur_id=? AND fin IS NULL", maintenant(), i)
        executer("UPDATE declencheur SET etat=0 WHERE id=?", i)


def _hote(u, d, donnees, avant, i):
    a = (d.get("adresse") or "").strip()
    if a and not re.fullmatch(r"[A-Za-z0-9._:\-]+", a):
        raise Erreur("Adresse invalide : une adresse IP ou un nom DNS est attendu.")
    if val("SELECT 1 FROM hote WHERE nom=? COLLATE NOCASE AND id<>?", d.get("nom", avant.get("nom")), i or 0):
        raise Erreur("Un hôte porte déjà ce nom.")


def _apres_hote(u, i, d, avant):
    if not avant:
        modifier("hote", i, dict(jeton=secrets.token_urlsafe(24)))
        m = val("SELECT id FROM modele WHERE nom='Ping'")
        if m and d.get("adresse"):
            executer("INSERT OR IGNORE INTO hote_modele VALUES(?,?)", i, m)
            moteur.appliquer_modele(i, m)
    if d.get("actif") == 0:
        executer("UPDATE probleme SET fin=? WHERE hote_id=? AND fin IS NULL", maintenant(), i)
        executer("UPDATE declencheur SET etat=0 WHERE element_id IN (SELECT id FROM element WHERE hote_id=?)", i)


def _dates(u, d, donnees, avant, i):
    if d.get("debut", avant.get("debut")) >= d.get("fin", avant.get("fin")):
        raise Erreur("La fin doit être après le début.")
    if not d.get("hote_id", avant.get("hote_id")) and not d.get("groupe_id", avant.get("groupe_id")):
        raise Erreur("Choisissez un hôte ou un groupe.")


def _alerte(u, d, donnees, avant, i):
    g = lambda k: d.get(k, avant.get(k))
    if g("canal") == "courriel" and not (g("utilisateur_id") or g("groupe_id")):
        raise Erreur("Choisissez l'utilisateur ou le groupe à prévenir.")
    if g("canal") != "courriel" and not re.match(r"https?://", g("url") or ""):
        raise Erreur("Indiquez l'adresse, qui commence par https://")
    if i and d.get("url") and d["url"] != avant.get("url") and d.get("jeton") == avant.get("jeton") and avant.get("jeton"):
        d["jeton"] = None                          # un jeton enregistré n'est pas envoyé à une autre adresse


S.CONTROLES.update(element=_element, declencheur=_declencheur, hote=_hote, maintenance=_dates, alerte=_alerte)
S.APRES.update(element=_apres_modele, declencheur=_apres_declencheur, hote=_apres_hote)


def _cascade_modele():
    """Supprimer un modèle retire aussi ce qu'il avait créé sur les hôtes."""
    e = "(SELECT id FROM element WHERE modele_id=?1 OR origine_id IN (SELECT id FROM element WHERE modele_id=?1))"
    d = "(SELECT id FROM declencheur WHERE element_id IN %s)" % e
    return ["DELETE FROM probleme WHERE declencheur_id IN " + d, "DELETE FROM mesure WHERE element_id IN " + e, "DELETE FROM tendance WHERE element_id IN " + e, "DELETE FROM declencheur WHERE element_id IN " + e,
            "DELETE FROM element WHERE origine_id IN (SELECT id FROM element WHERE modele_id=?1)", "DELETE FROM element WHERE modele_id=?1", "DELETE FROM hote_modele WHERE modele_id=?1"]


S.CASCADE["modele"] = _cascade_modele()
O = "SELECT id FROM element WHERE origine_id=?1"
S.CASCADE["element"] = ["DELETE FROM probleme WHERE declencheur_id IN (SELECT id FROM declencheur WHERE element_id IN (%s))" % O, "DELETE FROM mesure WHERE element_id IN (%s)" % O, "DELETE FROM tendance WHERE element_id IN (%s)" % O,
                        "DELETE FROM declencheur WHERE element_id IN (%s)" % O, "DELETE FROM element WHERE origine_id=?1"] + S.CASCADE["element"]
S.CASCADE["declencheur"] = ["DELETE FROM probleme WHERE declencheur_id IN (SELECT id FROM declencheur WHERE origine_id=?1)", "DELETE FROM declencheur WHERE origine_id=?1"] + S.CASCADE["declencheur"]
S.CASCADE["groupe_hote"] = ["DELETE FROM maintenance WHERE groupe_id=?1"]


# ------------------------------------------------------------------ états
def etat_hotes(ou="1=1", *a):
    """Hôtes avec leur état : ok, probleme (gravité), inconnu, inactif."""
    r = tous("""SELECT h.id,h.nom,h.adresse,h.actif,h.groupe_id,g.nom groupe,h.parent_id,h.agent_vu,(SELECT max(gravite) FROM probleme p WHERE p.hote_id=h.id AND p.fin IS NULL) gravite,(SELECT count(*) FROM probleme p WHERE p.hote_id=h.id AND p.fin IS NULL) problemes,
                (SELECT max(date) FROM element e WHERE e.hote_id=h.id) vu,(SELECT count(*) FROM element e WHERE e.hote_id=h.id AND e.actif=1) elements,(SELECT count(*) FROM element e WHERE e.hote_id=h.id AND e.actif=1 AND e.erreur<>'') erreurs
                FROM hote h LEFT JOIN groupe_hote g ON g.id=h.groupe_id WHERE %s ORDER BY sansaccent(h.nom)""" % ou, *a)
    for h in r:
        h["maintenance"] = moteur.masque(dict(h, parent_id=None)) == 1
        h["etat"] = "inactif" if not h["actif"] else "probleme" if h["problemes"] else "ok" if h["vu"] and time.time() - h["vu"] < 900 else "inconnu"
    return r


def liste_problemes(ou, *a, limite=300):
    r = tous("""SELECT p.*,h.nom hote,h.adresse,(SELECT count(*) FROM probleme_note n WHERE n.probleme_id=p.id) notes FROM probleme p LEFT JOIN hote h ON h.id=p.hote_id WHERE %s ORDER BY p.fin IS NOT NULL, p.gravite DESC, p.debut DESC LIMIT %d""" % (ou, limite), *a)
    m = dt.datetime.now()
    for p in r:
        p["duree"] = int(((lire_date(p["fin"]) if p["fin"] else m) - lire_date(p["debut"])).total_seconds())
    return r


@route("GET", "tableau")
def tableau(h, u, q, x):
    ho = etat_hotes()
    t = time.time()
    hauts = lambda motif, unite: tous("SELECT e.id,e.nom,e.valeur,h.id hote_id,h.nom hote FROM element e JOIN hote h ON h.id=e.hote_id WHERE h.actif=1 AND e.actif=1 AND e.unite=? AND sansaccent(e.nom) LIKE ? AND e.valeur IS NOT NULL AND e.date>? ORDER BY e.valeur DESC LIMIT 6", unite, motif, t - 1800)
    return dict(hotes=[{k: z[k] for k in ("id", "nom", "adresse", "etat", "gravite", "problemes", "groupe", "maintenance")} for z in ho], problemes=liste_problemes(UNPB, limite=30), gravites={g: val("SELECT count(*) FROM probleme WHERE fin IS NULL AND gravite=?", int(g)) for g, _ in GRAVITES},
                processeur=hauts("%processeur%", "%"), memoire=hauts("%memoire utilisee%", "%"), disque=hauts("%disque%", "%"), latence=hauts("%reponse%", "ms"), elements=val("SELECT count(*) FROM element e JOIN hote h ON h.id=e.hote_id WHERE e.actif=1 AND h.actif=1"),
                erreurs=val("SELECT count(*) FROM element e JOIN hote h ON h.id=e.hote_id WHERE e.actif=1 AND h.actif=1 AND e.erreur<>''"), debit=sum(1 for z in list(moteur.COMPTE) if t - z < 60))


@route("GET", "hotes")
def hotes(h, u, q, x):
    return etat_hotes()


@route("GET", "problemes")
def problemes(h, u, q, x):
    ou, a = "1=1", []
    if q.get("etat", "ouverts") == "ouverts":
        ou += " AND " + UNPB
    if q.get("gravite"):
        ou += " AND p.gravite>=?"
        a.append(int(q["gravite"]))
    if q.get("hote"):
        ou += " AND p.hote_id=?"
        a.append(int(q["hote"]))
    for m in (q.get("q") or "").split()[:5]:
        ou += " AND (sansaccent(p.nom) LIKE ? OR sansaccent(h.nom) LIKE ?)"
        a += ["%" + core.sans_accent(m) + "%"] * 2
    return liste_problemes(ou, *a)


@route("GET", r"problemes/(\d+)")
def probleme(h, u, q, x, i):
    r = liste_problemes("p.id=?", int(i))
    if not r:
        raise Erreur("Problème introuvable.", 404)
    p = r[0]
    d = un("SELECT d.*,e.nom element,e.unite FROM declencheur d JOIN element e ON e.id=d.element_id WHERE d.id=?", p["declencheur_id"]) or {}
    p["declencheur"] = d
    p["fil"] = [dict(n, auteur=nom_ref("utilisateur", n["auteur_id"])) for n in tous("SELECT * FROM probleme_note WHERE probleme_id=? ORDER BY id", p["id"])]
    p["envois"] = tous("SELECT e.*,a.nom alerte FROM envoi e LEFT JOIN alerte a ON a.id=e.alerte_id WHERE e.probleme_id=? ORDER BY e.id", p["id"])
    p["precedents"] = tous("SELECT id,debut,fin,valeur FROM probleme WHERE declencheur_id=? AND id<>? ORDER BY id DESC LIMIT 10", p["declencheur_id"], p["id"])
    return p


@route("POST", r"problemes/(\d+)")
def probleme_agir(h, u, q, x, i):
    exiger(u, OPER)
    p = un("SELECT * FROM probleme WHERE id=?", int(i))
    if not p:
        raise Erreur("Problème introuvable.", 404)
    t = str(x.get("texte") or "").strip()[:5000]
    with tx():
        if x.get("prendre") is not None:
            modifier("probleme", p["id"], dict(pris=1 if x["prendre"] else 0))
            t = t or ("Pris en compte" if x["prendre"] else "Prise en compte annulée")
        if x.get("fermer"):
            if p["fin"]:
                raise Erreur("Ce problème est déjà terminé.")
            modifier("probleme", p["id"], dict(fin=maintenant()))
            executer("UPDATE declencheur SET etat=0 WHERE id=?", p["declencheur_id"])
            t = "Fermé à la main. " + t
        if not t:
            raise Erreur("Écrivez un commentaire.")
        inserer("probleme_note", dict(probleme_id=p["id"], date=maintenant(), auteur_id=u["id"], texte=t))
    return dict(ok=True)


# ------------------------------------------------------------------ hôtes
def _elements(hid):
    r = tous("SELECT id,nom,sonde,cible,option,unite,valeur_type,valeur,precedente,texte,date,erreur,actif,origine_id,intervalle FROM element WHERE hote_id=? ORDER BY sansaccent(nom)", hid)
    t0 = int(time.time()) - 7200
    pts = {}
    for m in tous("SELECT element_id,t/240 b,avg(v) v FROM mesure WHERE t>? AND element_id IN (SELECT id FROM element WHERE hote_id=?) GROUP BY element_id,b ORDER BY b", t0, hid):
        pts.setdefault(m["element_id"], []).append(m["v"])
    for e in r:
        e["mini"] = pts.get(e["id"], [])
        e["affiche"] = e["texte"] if e["valeur_type"] == "texte" else moteur.formater(e["valeur"], e["unite"] or "")
        e["date"] = dt.datetime.fromtimestamp(e["date"]).strftime("%Y-%m-%d %H:%M:%S") if e["date"] else None
    return r


def _detail_hote(u, i, d):
    e = (etat_hotes("h.id=?", i) or [{}])[0]
    r = dict(etat=e, elements=_elements(i), modeles=tous("SELECT m.id,m.nom FROM hote_modele x JOIN modele m ON m.id=x.modele_id WHERE x.hote_id=? ORDER BY 2", i), problemes=liste_problemes("p.hote_id=?", i, limite=25),
             declencheurs=tous("SELECT d.id,d.nom,d.gravite,d.etat,d.actif,e.nom element FROM declencheur d JOIN element e ON e.id=d.element_id WHERE e.hote_id=? ORDER BY 2", i), enfants=tous("SELECT id,nom FROM hote WHERE parent_id=? ORDER BY 2", i),
             agent=dict(vu=d.get("agent_vu"), version=d.get("agent_version"), infos=json.loads(d.get("agent_infos") or "{}")))
    d.pop("jeton", None), d.pop("agent_infos", None)
    if u["profil"] in CONF:
        r["jeton"] = val("SELECT jeton FROM hote WHERE id=?", i)
    return r


S.DETAILS["hote"] = _detail_hote
S.DETAILS["modele"] = lambda u, i, d: dict(elements=tous("SELECT id,nom,sonde,cible,unite,intervalle FROM element WHERE modele_id=? ORDER BY sansaccent(nom)", i), declencheurs=tous("SELECT d.id,d.nom,d.gravite,e.nom element FROM declencheur d JOIN element e ON e.id=d.element_id WHERE e.modele_id=? ORDER BY 2", i),
                                           hotes=tous("SELECT h.id,h.nom,h.adresse FROM hote_modele x JOIN hote h ON h.id=x.hote_id WHERE x.modele_id=? ORDER BY sansaccent(h.nom)", i))
S.DETAILS["element"] = lambda u, i, d: dict(declencheurs=tous("SELECT id,nom,gravite,etat FROM declencheur WHERE element_id=?", i))


def _enrichir_element(u, l):
    for e in l:
        v = un("SELECT valeur,texte,unite,valeur_type,erreur FROM element WHERE id=?", e["id"])
        e["derniere"] = v["texte"] if v["valeur_type"] == "texte" else moteur.formater(v["valeur"], v["unite"] or "")
        e["erreur"] = v["erreur"]


S.ENRICHIR["element"] = _enrichir_element


@route("POST", r"hotes/(\d+)/(modele|jeton|tester|interfaces)")
def hote_action(h, u, q, x, i, a):
    exiger(u, CONF)
    ho = un("SELECT * FROM hote WHERE id=?", int(i))
    if not ho:
        raise Erreur("Hôte introuvable.", 404)
    if a == "modele":
        m = int(x.get("modele_id") or 0)
        if not val("SELECT 1 FROM modele WHERE id=?", m):
            raise Erreur("Choisissez un modèle.")
        with tx():
            if x.get("retirer"):
                moteur.retirer_modele(ho["id"], m)
            else:
                executer("INSERT OR IGNORE INTO hote_modele VALUES(?,?)", ho["id"], m)
                moteur.appliquer_modele(ho["id"], m)
        journal(u, "modèle retiré" if x.get("retirer") else "modèle ajouté", "hote", ho["id"], nom_ref("modele", m))
    elif a == "jeton":
        modifier("hote", ho["id"], dict(jeton=secrets.token_urlsafe(24)))
        journal(u, "nouveau jeton d'agent", "hote", ho["id"])
    elif a == "tester":
        e = un("SELECT * FROM element WHERE id=? AND hote_id=?", int(x.get("element_id") or 0), ho["id"])
        if not e:
            raise Erreur("Élément introuvable.", 404)
        if e["sonde"] in RECUES:
            raise Erreur("Cette valeur est envoyée par la machine : elle ne peut pas être demandée.")
        try:
            v = sondes.mesurer(e, ho, param("delai_sonde"))
        except sondes.Echec as z:
            raise Erreur(str(z))
        with tx():
            moteur.recevoir(e["id"], v, time.time())
        return dict(message="Valeur reçue : %s" % (moteur.formater(v, e["unite"] if not e["multiplicateur"] and not e["par_seconde"] else "")))
    else:
        try:
            itf = moteur.interfaces_snmp(ho)
        except (sondes.Echec, OSError) as z:
            raise Erreur(str(z))
        if not x.get("creer"):
            deja = {e["decouverte"] for e in tous("SELECT decouverte FROM element WHERE hote_id=?", ho["id"])}
            return [dict(id=k, nom=n, actif=e, suivi="snmp:" + k in deja) for k, (n, e) in itf.items()]
        m, n = maintenant(), 0
        hc = (ho["snmp_version"] or "2c") != "1"
        with tx():
            for k in x["creer"][:200]:
                if k not in itf or val("SELECT 1 FROM element WHERE hote_id=? AND decouverte=?", ho["id"], "snmp:" + k):
                    continue
                nom = itf[k][0]
                base = dict(hote_id=ho["id"], sonde="snmp", intervalle=60, valeur_type="nombre", actif=1, cree=m, modifie=m, decouverte="snmp:" + k)
                for lib, oid in (("reçu", "1.3.6.1.2.1.31.1.1.1.6." if hc else "1.3.6.1.2.1.2.2.1.10."), ("envoyé", "1.3.6.1.2.1.31.1.1.1.10." if hc else "1.3.6.1.2.1.2.2.1.16.")):
                    inserer("element", dict(base, nom="%s : débit %s" % (nom, lib), cible=oid + k, unite="bit/s", par_seconde=1, multiplicateur=8))
                e = inserer("element", dict(base, nom="%s : état du lien" % nom, cible="1.3.6.1.2.1.2.2.1.8." + k, unite=""))
                inserer("declencheur", dict(nom="Lien %s coupé sur {HOTE}" % nom, element_id=e, fonction="dernier", periode=0, operateur="!=", seuil="1", gravite="3", actif=1, etat=0, cree=m, modifie=m))
                n += 1
        return dict(message="%d interface(s) ajoutée(s)." % n)
    return dict(ok=True)


# ------------------------------------------------------------------ historique et graphiques
@route("GET", "dernieres")
def dernieres(h, u, q, x):
    ou, a = "h.actif=1 AND e.actif=1", []
    if q.get("groupe"):
        ou += " AND h.groupe_id=?"
        a.append(int(q["groupe"]))
    if q.get("erreurs"):
        ou += " AND e.erreur<>''"
    for m in (q.get("q") or "").split()[:6]:
        ou += " AND (sansaccent(e.nom) LIKE ? OR sansaccent(h.nom) LIKE ?)"
        a += ["%" + core.sans_accent(m) + "%"] * 2
    r = tous("SELECT e.id,e.nom,e.unite,e.valeur,e.texte,e.valeur_type,e.date,e.erreur,h.id hote_id,h.nom hote FROM element e JOIN hote h ON h.id=e.hote_id WHERE %s ORDER BY sansaccent(h.nom),sansaccent(e.nom) LIMIT 500" % ou, *a)
    for e in r:
        e["affiche"] = e["texte"] if e["valeur_type"] == "texte" else moteur.formater(e["valeur"], e["unite"] or "")
        e["date"] = dt.datetime.fromtimestamp(e["date"]).strftime("%Y-%m-%d %H:%M:%S") if e["date"] else None
    return r


@route("GET", "series")
def series(h, u, q, x):
    ids = [int(i) for i in (q.get("ids") or "").split(",") if i.strip().isdigit()][:8]
    fin = int(lire_date(q["jusque"]).timestamp()) if q.get("jusque") else int(time.time())
    dep = int(lire_date(q["depuis"]).timestamp()) if q.get("depuis") else fin - min(max(int(q.get("heures") or 6), 1), 24 * 730) * 3600
    if dep >= fin:
        raise Erreur("La date de début est après la date de fin.")
    pas = max(60, (fin - dep) // 300)
    detail = dep >= time.time() - param("historique_jours") * 86400 and fin - dep <= 8 * 86400
    r = []
    for i in ids:
        e = un("SELECT e.id,e.nom,e.unite,e.valeur_type,h.nom hote,e.hote_id FROM element e LEFT JOIN hote h ON h.id=e.hote_id WHERE e.id=?", i)
        if not e or e["valeur_type"] == "texte":
            continue
        if detail:
            p = tous("SELECT (t-?)/? b,min(v) i,avg(v) a,max(v) x FROM mesure WHERE element_id=? AND t BETWEEN ? AND ? GROUP BY b ORDER BY b", dep, pas, i, dep, fin)
        else:
            pas = max(3600, pas)
            p = tous("SELECT (t-?)/? b,min(mini) i,sum(moy*n)/sum(n) a,max(maxi) x FROM tendance WHERE element_id=? AND t BETWEEN ? AND ? GROUP BY b ORDER BY b", dep, pas, i, dep - 3599, fin)
        e["points"] = [[dep + z["b"] * pas, round(z["i"], 4), round(z["a"], 4), round(z["x"], 4)] for z in p]
        e["seuils"] = [dict(v=float(str(d["seuil"]).replace(",", ".")), g=int(d["gravite"])) for d in tous("SELECT seuil,gravite FROM declencheur WHERE element_id=? AND actif=1 AND fonction IN ('dernier','moyenne','min','max') AND operateur IN ('>','<')", i) if re.fullmatch(r"-?\d+([.,]\d+)?", str(d["seuil"] or ""))]
        r.append(e)
    return dict(series=r, depuis=dep, jusque=fin, pas=pas)


@route("GET", "graphiques")
def graphiques(h, u, q, x):
    return [dict(g, elements=json.loads(g["elements"])) for g in tous("SELECT * FROM graphique ORDER BY sansaccent(nom)")]


@route("POST", "graphiques")
def graphique_enreg(h, u, q, x):
    exiger(u, OPER)
    if x.get("supprimer"):
        executer("DELETE FROM graphique WHERE id=?", int(x["supprimer"]))
        return dict(ok=True)
    n, l = str(x.get("nom") or "").strip()[:150], [int(i) for i in x.get("elements") or []][:8]
    if not n or not l:
        raise Erreur("Donnez un nom et choisissez au moins un élément.")
    return dict(id=inserer("graphique", dict(nom=n, elements=json.dumps(l), auteur_id=u["id"])))


# ------------------------------------------------------------------ cartes
@route("GET", "cartes")
def cartes(h, u, q, x):
    return tous("SELECT id,nom,modifie FROM carte ORDER BY sansaccent(nom)")


@route("GET", r"cartes/(\d+)")
def carte(h, u, q, x, i):
    c = un("SELECT * FROM carte WHERE id=?", int(i))
    if not c:
        raise Erreur("Carte introuvable.", 404)
    c["donnees"] = json.loads(c["donnees"] or '{"noeuds":[],"liens":[]}')
    et = {z["id"]: z for z in etat_hotes()}
    c["etats"] = {n["hote"]: {k: et[n["hote"]][k] for k in ("nom", "adresse", "etat", "gravite", "problemes", "maintenance")} for n in c["donnees"]["noeuds"] if n.get("hote") in et}
    c["mesures"] = {}
    for l in c["donnees"]["liens"]:
        e = un("SELECT id,nom,valeur,unite,texte,valeur_type FROM element WHERE id=?", l.get("element") or 0)
        if e:
            c["mesures"][e["id"]] = dict(nom=e["nom"], affiche=e["texte"] if e["valeur_type"] == "texte" else moteur.formater(e["valeur"], e["unite"] or ""))
    return c


@route("POST", r"cartes")
def carte_enreg(h, u, q, x):
    exiger(u, CONF)
    i = int(x.get("id") or 0)
    if x.get("supprimer"):
        executer("DELETE FROM carte WHERE id=?", i)
        return dict(ok=True)
    d = dict(modifie=maintenant())
    if "nom" in x:
        d["nom"] = str(x["nom"]).strip()[:150]
        if not d["nom"]:
            raise Erreur("Donnez un nom à la carte.")
    if "donnees" in x:
        n = [dict(id=str(z["id"])[:20], hote=int(z["hote"]) if z.get("hote") else None, nom=str(z.get("nom") or "")[:80], x=max(0, min(2000, float(z["x"]))), y=max(0, min(1400, float(z["y"])))) for z in x["donnees"].get("noeuds", [])[:300]]
        ids = {z["id"] for z in n}
        l = [dict(a=str(z["a"]), b=str(z["b"]), element=int(z["element"]) if z.get("element") else None) for z in x["donnees"].get("liens", [])[:600] if str(z["a"]) in ids and str(z["b"]) in ids]
        d["donnees"] = json.dumps(dict(noeuds=n, liens=l))
    if i:
        modifier("carte", i, d)
    else:
        i = inserer("carte", d)
    return dict(id=i)


# ------------------------------------------------------------------ disponibilité, découverte, essais
@route("GET", "disponibilite")
def disponibilite(h, u, q, x):
    fin = min(lire_date(q["jusque"]) + dt.timedelta(1), dt.datetime.now()) if q.get("jusque") else dt.datetime.now()
    dep = lire_date(q["depuis"]) if q.get("depuis") else fin - dt.timedelta(30)
    if dep >= fin:
        raise Erreur("La date de début est après la date de fin.")
    g = min(max(int(q.get("gravite") or 4), 0), 5)
    r = []
    for ho in tous("SELECT h.id,h.nom,h.cree,g.nom groupe FROM hote h LEFT JOIN groupe_hote g ON g.id=h.groupe_id WHERE h.actif=1 ORDER BY sansaccent(h.nom)"):
        d0 = max(dep, lire_date(ho["cree"]))
        if d0 >= fin:
            continue
        total, panne, n, courant = (fin - d0).total_seconds(), 0.0, 0, None
        for p in tous("SELECT debut,fin FROM probleme WHERE hote_id=? AND gravite>=? AND masque<>1 AND debut<? AND (fin IS NULL OR fin>?) ORDER BY debut", ho["id"], g, ecrire_date(fin), ecrire_date(d0)):
            a, b = max(d0, lire_date(p["debut"])), min(fin, lire_date(p["fin"]) if p["fin"] else fin)
            n += 1
            if courant and a <= courant[1]:               # deux problèmes en même temps ne comptent qu'une fois
                courant[1] = max(courant[1], b)
            else:
                if courant:
                    panne += (courant[1] - courant[0]).total_seconds()
                courant = [a, b]
        if courant:
            panne += (courant[1] - courant[0]).total_seconds()
        r.append(dict(id=ho["id"], nom=ho["nom"], groupe=ho["groupe"], taux=round(100 * (1 - panne / total), 3), panne=int(panne), incidents=n))
    return dict(depuis=dep.strftime("%Y-%m-%d"), jusque=(fin - dt.timedelta(seconds=1)).strftime("%Y-%m-%d"), gravite=g, hotes=r)


@route("GET", "decouverte")
def decouverte(h, u, q, x):
    exiger(u, CONF)
    con = {z["adresse"]: z["id"] for z in tous("SELECT id,adresse FROM hote")}
    return dict(moteur.SCAN, trouves=[dict(z, hote=con.get(z["ip"])) for z in sorted(moteur.SCAN.get("trouves", []), key=lambda z: [int(k) for k in z["ip"].split(".")])]) if moteur.SCAN else {}


@route("POST", "decouverte")
def decouverte_lancer(h, u, q, x):
    exiger(u, CONF)
    from mcsocle.objets import enregistrer
    if x.get("ajouter"):
        n = 0
        with tx():
            for z in x["ajouter"][:1024]:
                ip, nom = str(z.get("ip")), str(z.get("nom") or z.get("ip")).strip()[:100]
                if not val("SELECT 1 FROM hote WHERE adresse=?", ip):
                    if val("SELECT 1 FROM hote WHERE nom=? COLLATE NOCASE", nom):
                        nom = "%s (%s)" % (nom, ip)
                    enregistrer(u, "hote", dict(nom=nom, adresse=ip, groupe_id=x.get("groupe_id")))
                    n += 1
        return dict(message="%d hôte(s) ajouté(s)." % n)
    moteur.decouvrir(u, str(x.get("plage") or ""))
    return dict(ok=True)


@route("POST", r"alertes/(\d+)/essai")
def alerte_essai(h, u, q, x, i):
    exiger(u, CONF)
    a = un("SELECT * FROM alerte WHERE id=?", int(i))
    if not a:
        raise Erreur("Alerte introuvable.", 404)
    ho = un("SELECT id FROM hote ORDER BY id LIMIT 1") or dict(id=0)
    return dict(message=moteur.envoyer(a, dict(id=0, declencheur_id=0, hote_id=ho["id"], nom="Essai d'alerte MCIE Supervision", gravite=int(a["gravite"] or 0), debut=maintenant(), fin=None, valeur="essai"), "essai"))


# ------------------------------------------------------------------ réception de l'agent MCIE et téléchargement des agents
def recevoir_agent(g, m, q):
    try:
        brut = g.corps_recu(1048576)
        if g.command != "POST" or not param("agent_actif"):
            raise Erreur("Réception désactivée", 403)
        if not moteur.reseau_autorise(g.ip):
            raise Erreur("Adresse %s non autorisée (Réglages › Agents)" % g.ip, 403)
        j = (g.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
        h = un("SELECT * FROM hote WHERE jeton=? AND actif=1", j) if j else None
        if not h or not hmac.compare_digest(h["jeton"], j):
            raise Erreur("Jeton d'agent inconnu, ou hôte non surveillé", 401)
        try:
            d = json.loads(brut)
        except ValueError:
            raise Erreur("JSON illisible")
        if not isinstance(d, dict):
            raise Erreur("JSON illisible")
        return g.envoyer(200, dict(ok=True, valeurs=moteur.recevoir_agent(h, d)))
    except Erreur as e:
        g.close_connection = True
        return g.envoyer(e.code, dict(erreur=str(e)))


def agent_fichier(g, m, q):
    f = AGENTS / m.group(1)
    if m.group(1) not in ("mcie-agent.py", "mcie-agent.ps1", "installer-agent.sh", "installer-agent.ps1") or not f.is_file():
        return g.envoyer(404, b"Introuvable", "text/plain; charset=utf-8")
    return g.envoyer(200, f.read_bytes(), "text/plain; charset=utf-8")


S.CHEMINS += [(re.compile(r"^/agent$"), recevoir_agent), (re.compile(r"^/agents/([\w.-]+)$"), agent_fichier)]


def empreinte_cert():
    """Empreinte SHA-256 du certificat, pour que l'agent vérifie qu'il parle au bon serveur."""
    import ssl
    try:
        return hashlib.sha256(ssl.PEM_cert_to_DER_cert(re.search(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", Path(core.conf()["cert"]).read_text(), re.S).group())).hexdigest()
    except (OSError, AttributeError, ValueError):
        return ""


S.MOI.append(lambda u: dict(gravites=GRAVITES, configure=u["profil"] in CONF, agit=u["profil"] in OPER, empreinte=empreinte_cert() if u["profil"] in CONF else "", nb=dict(
    problemes=val("SELECT count(*) FROM probleme WHERE fin IS NULL"), graves=val("SELECT count(*) FROM probleme WHERE fin IS NULL AND gravite>=4 AND masque=0"))))


@route("GET", "etat_court")
def etat_court(h, u, q, x):
    return S.MOI[-1](u)["nb"]


S.RECHERCHES.append(lambda u, t: [dict(url="o/hote/%d" % r["id"], nom=r["nom"], type="Hôte", plus=r["adresse"] or "") for r in tous("SELECT id,nom,adresse FROM hote WHERE sansaccent(nom) LIKE ? OR adresse LIKE ? LIMIT 30", "%" + core.sans_accent(t) + "%", "%" + t + "%")] +
                    [dict(url="element/%d" % r["id"], nom=r["nom"], type="Élément", plus=r["h"]) for r in tous("SELECT e.id,e.nom,h.nom h FROM element e JOIN hote h ON h.id=e.hote_id WHERE sansaccent(e.nom) LIKE ? LIMIT 30", "%" + core.sans_accent(t) + "%")] +
                    [dict(url="probleme/%d" % r["id"], nom=r["nom"], type="Problème", plus=r["debut"]) for r in tous("SELECT id,nom,debut FROM probleme WHERE sansaccent(nom) LIKE ? ORDER BY id DESC LIMIT 20", "%" + core.sans_accent(t) + "%")])
S.TACHES += [("Déclencheurs d'absence", 30, moteur.absences), ("Alertes", 15, moteur.alerter), ("Tendances et historique", 900, moteur.tendances)]
S.DEMARRAGE.append(moteur.demarrer)


def _diag():
    try:
        r = sondes.ping("127.0.0.1", 1, 1)
        yield r[0] > 0, "ping : " + ("autorisé" if r[0] else "sans réponse de la machine elle-même")
    except sondes.Echec as e:
        yield False, str(e)
    v = val("SELECT max(date) FROM element")
    yield bool(v and time.time() - v < 600), "dernière mesure : " + (dt.datetime.fromtimestamp(v).strftime("%d/%m/%Y %H:%M:%S") if v else "aucune")


appli.DIAGNOSTIC.append(_diag)
