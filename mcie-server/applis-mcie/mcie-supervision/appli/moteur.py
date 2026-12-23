# -*- coding: utf-8 -*-
"""MCIE Supervision : planification des sondes, déclencheurs, problèmes, alertes, tendances."""
import collections
import datetime as dt
import ipaddress
import json
import queue
import re
import socket
import ssl
import struct
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from mcsocle import core, courriel
from mcsocle.core import Erreur, ecrire_date, executer, inserer, journal, maintenant, modifier, param, tous, tx, un, val

from . import sondes
from .schema import GRAVITES

RESULTATS = queue.Queue(maxsize=50000)
EN_COURS = set()
VERROU = threading.Lock()
COMPTE = collections.deque(maxlen=20000)          # horodatages des dernières mesures (débit affiché)


# ------------------------------------------------------------------ modèles
COPIE_E = ("nom", "sonde", "cible", "option", "intervalle", "unite", "valeur_type", "multiplicateur", "par_seconde", "actif")
COPIE_D = ("nom", "fonction", "periode", "operateur", "seuil", "retour", "gravite", "actif", "consigne")


def appliquer_modele(hid, mid):
    """Crée ou met à jour les éléments et déclencheurs de l'hôte à partir du modèle."""
    m = maintenant()
    for e in tous("SELECT * FROM element WHERE modele_id=?", mid):
        d = {k: e[k] for k in COPIE_E}
        i = val("SELECT id FROM element WHERE hote_id=? AND origine_id=?", hid, e["id"])
        if i:
            modifier("element", i, dict(d, modifie=m))
        else:                                       # un élément déjà découvert par l'agent est repris, pas doublé
            i = val("SELECT id FROM element WHERE hote_id=? AND sonde=? AND cible=? AND origine_id IS NULL AND coalesce(option,'')=?", hid, e["sonde"], e["cible"], e["option"] or "")
            if i:
                modifier("element", i, dict(d, origine_id=e["id"], modifie=m))
            else:
                i = inserer("element", dict(d, hote_id=hid, origine_id=e["id"], cree=m, modifie=m, prochain=0))
        for t in tous("SELECT * FROM declencheur WHERE element_id=?", e["id"]):
            x = {k: t[k] for k in COPIE_D}
            n = val("SELECT id FROM declencheur WHERE element_id=? AND origine_id=?", i, t["id"])
            if n:
                modifier("declencheur", n, dict(x, modifie=m))
            else:
                inserer("declencheur", dict(x, element_id=i, origine_id=t["id"], cree=m, modifie=m, etat=0))
        gardes = [t["id"] for t in tous("SELECT id FROM declencheur WHERE element_id=?", e["id"])] or [0]
        for t in tous("SELECT id FROM declencheur WHERE element_id=? AND origine_id IS NOT NULL AND origine_id NOT IN (%s)" % ",".join(map(str, gardes)), i):
            _supprimer("declencheur", t["id"])


def _supprimer(cle, i):
    from mcsocle import registre as S
    for r in S.CASCADE[cle]:
        executer(r, i)
    executer("DELETE FROM %s WHERE id=?" % cle, i)


def retirer_modele(hid, mid):
    for e in tous("SELECT id FROM element WHERE hote_id=? AND origine_id IN (SELECT id FROM element WHERE modele_id=?)", hid, mid):
        _supprimer("element", e["id"])
    executer("DELETE FROM hote_modele WHERE hote_id=? AND modele_id=?", hid, mid)


def propager(mid):
    """Après une modification du modèle : tous les hôtes reliés suivent."""
    for h in tous("SELECT hote_id FROM hote_modele WHERE modele_id=?", mid):
        appliquer_modele(h["hote_id"], mid)


# ------------------------------------------------------------------ valeurs reçues
def _nombre(v):
    if isinstance(v, (int, float)):
        return float(v)
    m = re.match(r"\s*(-?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?)", str(v))
    if not m:
        raise sondes.Echec("Nombre attendu, reçu : %s" % str(v)[:60])
    return float(m.group(1).replace(",", "."))


def recevoir(eid, v, t, erreur=None):
    """Enregistre une mesure et évalue les déclencheurs (dans une transaction)."""
    e = un("SELECT * FROM element WHERE id=?", eid)
    if not e:
        return
    if erreur:
        modifier("element", eid, dict(erreur=erreur[:300]))
        return
    if e["valeur_type"] == "texte":
        ancien = e["texte"]
        modifier("element", eid, dict(texte=str(v)[:4000], date=t, erreur=None))
        evaluer(dict(e, texte=str(v), date=t, _ancien=ancien), t)
        return
    try:
        b = _nombre(v)
    except sondes.Echec as x:
        modifier("element", eid, dict(erreur=str(x)))
        return
    n = b
    if e["par_seconde"]:
        modifier("element", eid, dict(brut=b, brut_date=t, erreur=None))
        if e["brut"] is None or not e["brut_date"] or t <= e["brut_date"] or b < e["brut"]:      # première mesure, ou compteur remis à zéro
            return
        n = (b - e["brut"]) / (t - e["brut_date"])
    n = round(n * (e["multiplicateur"] or 1), 6)
    modifier("element", eid, dict(precedente=e["valeur"], valeur=n, date=t, erreur=None))
    executer("INSERT OR REPLACE INTO mesure VALUES(?,?,?)", eid, int(t), n)
    COMPTE.append(time.time())
    evaluer(dict(e, precedente=e["valeur"], valeur=n, date=t), t)


def _comparer(a, op, b):
    return {">": a > b, "<": a < b, "=": abs(a - b) < 1e-9, "!=": abs(a - b) >= 1e-9}[op]


def _valeur(d, e, t):
    f = d["fonction"]
    if f == "dernier":
        return e["valeur"]
    dep = int(t - max(1, d["periode"] or 1) * 60)
    r = un("SELECT avg(v) a, min(v) i, max(v) x, count(*) n, min(t) p FROM mesure WHERE element_id=? AND t>?", e["id"], dep)
    if not r["n"]:
        return None
    # la période doit être couverte par des mesures : pas d'alerte « depuis 3 minutes » après une seule valeur
    if r["p"] > dep + max(e["intervalle"] or 60, 60) * 1.6 and not val("SELECT 1 FROM mesure WHERE element_id=? AND t<=?", e["id"], dep):
        return None
    return {"moyenne": r["a"], "min": r["i"], "max": r["x"]}[f]


def formater(v, unite=""):
    if v is None:
        return ""
    if not isinstance(v, (int, float)):
        return str(v)
    if unite == "s" and v >= 60:
        j, h, m = int(v // 86400), int(v % 86400 // 3600), int(v % 3600 // 60)
        return " ".join(x for x in ("%d j" % j if j else "", "%d h" % h if h else "", "%d min" % m if m and not j else "") if x)
    if unite in ("o", "bit/s", "o/s"):
        base = 1000 if unite == "bit/s" else 1024
        for p in ("", "K", "M", "G", "T"):
            if abs(v) < base or p == "T":
                return "%s %s%s" % (("%.1f" % v).rstrip("0").rstrip(".").replace(".", ","), p, unite)
            v /= base
    return ("%.2f" % v).rstrip("0").rstrip(".").replace(".", ",") + (" " + unite if unite else "")


def evaluer(e, t):
    for d in tous("SELECT * FROM declencheur WHERE element_id=? AND actif=1 AND fonction<>'absence'", e["id"]):
        f, actif = d["fonction"], bool(d["etat"])
        if f in ("contient", "sans"):
            x = (d["seuil"] or "").lower() in (e["texte"] or str(e["valeur"] or "")).lower()
            etat_ = x if f == "contient" else not x
            v = e["texte"]
        elif f == "change":
            v, a = (e["texte"], e.get("_ancien")) if e["valeur_type"] == "texte" else (e["valeur"], e["precedente"])
            etat_ = a is not None and a != v
        else:
            v = _valeur(d, e, t)
            if v is None:
                continue
            try:
                etat_ = _comparer(v, d["operateur"] or ">", _nombre(d["seuil"] or 0))
                if actif and not etat_ and d["retour"] not in (None, "") and d["operateur"] in (">", "<"):
                    etat_ = _comparer(v, d["operateur"], _nombre(d["retour"]))      # reste en problème jusqu'au seuil de rétablissement
            except sondes.Echec:
                continue
        basculer(d, e, etat_, v)


def absences():
    """Déclencheurs « absence de données »."""
    t = time.time()
    for d in tous("SELECT d.*,e.date edate,e.hote_id,e.cree ecree,e.id eid FROM declencheur d JOIN element e ON e.id=d.element_id JOIN hote h ON h.id=e.hote_id WHERE d.fonction='absence' AND d.actif=1 AND e.actif=1 AND h.actif=1"):
        ref_ = d["edate"] or time.mktime(core.lire_date(d["ecree"]).timetuple())
        try:
            lim = _nombre(d["seuil"] or d["periode"] or 5) * 60
        except sondes.Echec:
            continue
        with tx():
            basculer(d, un("SELECT * FROM element WHERE id=?", d["eid"]), t - max(ref_, DEMARRE) > lim, "%d min" % ((t - ref_) // 60))
    return "fait"


DEMARRE = time.time()              # après un arrêt du serveur, on laisse le temps aux données d'arriver


def basculer(d, e, probleme, v):
    if bool(d["etat"]) == bool(probleme) or not e["hote_id"]:
        return
    h = un("SELECT * FROM hote WHERE id=?", e["hote_id"])
    executer("UPDATE declencheur SET etat=?, change=? WHERE id=?", int(probleme), time.time(), d["id"])
    m = maintenant()
    if probleme:
        txt = formater(v, e["unite"] or "")
        inserer("probleme", dict(declencheur_id=d["id"], hote_id=h["id"], nom=(d["nom"] or "").replace("{HOTE}", h["nom"]).replace("{VALEUR}", txt)[:300], gravite=int(d["gravite"] or 0), debut=m, valeur=txt[:200], masque=masque(h)))
    else:
        executer("UPDATE probleme SET fin=? WHERE declencheur_id=? AND fin IS NULL", m, d["id"])


def masque(h):
    """1 : maintenance ; 2 : un hôte dont celui-ci dépend est en panne."""
    m = maintenant()
    if val("SELECT 1 FROM maintenance WHERE debut<=? AND fin>=? AND (hote_id=? OR (groupe_id IS NOT NULL AND groupe_id=?))", m, m, h["id"], h["groupe_id"]):
        return 1
    p, vus = h["parent_id"], {h["id"]}
    while p and p not in vus:
        vus.add(p)
        if val("SELECT 1 FROM probleme WHERE hote_id=? AND fin IS NULL AND gravite=5", p):
            return 2
        p = val("SELECT parent_id FROM hote WHERE id=?", p)
    return 0


def remasquer():
    """Les problèmes ouverts changent d'état quand une maintenance commence ou finit, ou quand le parent tombe."""
    for p in tous("SELECT p.id,p.masque,p.hote_id FROM probleme p WHERE p.fin IS NULL"):
        h = un("SELECT * FROM hote WHERE id=?", p["hote_id"])
        n = masque(h) if h else 0
        if n != p["masque"]:
            modifier("probleme", p["id"], dict(masque=n))


# ------------------------------------------------------------------ alertes
def _post(url, donnees, jeton, verifier):
    if not re.match(r"https?://", url or ""):
        raise Erreur("Adresse invalide")
    c = ssl.create_default_context()
    if not verifier:
        c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
    ent = {"Content-Type": "application/json", "User-Agent": "MCIE-Supervision"}
    if jeton:
        ent["Authorization"] = "Bearer " + jeton
    try:
        with urllib.request.urlopen(urllib.request.Request(url, json.dumps(donnees).encode(), ent), timeout=15, context=c) as r:
            return r.read(20000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise Erreur("Réponse %d : %s" % (e.code, e.read(300).decode("utf-8", "replace")))
    except (OSError, ValueError) as e:
        raise Erreur(str(e))


def envoyer(a, p, quoi):
    """Envoie une alerte ; renvoie le détail affiché dans l'historique."""
    h, d = un("SELECT * FROM hote WHERE id=?", p["hote_id"]) or {}, un("SELECT * FROM declencheur WHERE id=?", p["declencheur_id"]) or {}
    grav = dict(GRAVITES).get(str(p["gravite"]))
    titre = {"debut": "Problème", "rappel": "Toujours en cours", "fin": "Rétabli", "essai": "Essai"}[quoi]
    url = param("url").rstrip("/")
    corps = "\n".join(x for x in ("%s : %s" % (titre, p["nom"]), "", "Hôte : %s (%s)" % (h.get("nom", ""), h.get("adresse") or "sans adresse"), "Gravité : " + str(grav), "Début : " + str(p["debut"]), "Fin : %s" % p["fin"] if p["fin"] else "",
                                  "Valeur : %s" % p["valeur"] if p["valeur"] else "", "\nQue faire : " + d["consigne"] if d.get("consigne") else "", "\n%s/#/probleme/%s" % (url, p["id"]) if url else "") if x is not None)
    if a["canal"] == "courriel":
        gens = {}
        if a["utilisateur_id"]:
            gens[a["utilisateur_id"]] = val("SELECT mail FROM utilisateur WHERE id=? AND actif=1", a["utilisateur_id"])
        if a["groupe_id"]:
            m = val("SELECT mail FROM groupe WHERE id=?", a["groupe_id"])
            if m:
                gens["g"] = m
            else:
                gens.update({x["id"]: x["mail"] for x in tous("SELECT u.id,u.mail FROM membre m JOIN utilisateur u ON u.id=m.utilisateur_id WHERE m.groupe_id=? AND u.actif=1", a["groupe_id"])})
        for i in gens:
            if i != "g":
                inserer("notif", dict(utilisateur_id=i, date=maintenant(), texte="%s : %s" % (titre, p["nom"]), url="probleme/%s" % p["id"]))
        ad = sorted({x for x in gens.values() if x})
        if not ad:
            raise Erreur("Aucune adresse e-mail pour ce destinataire")
        for x in ad:
            courriel.en_file(x, "[%s] %s" % (grav if quoi != "fin" else "Rétabli", p["nom"]), corps)
        return ("mis en file : " if param("smtp_actif") else "envoi de courriel non activé : ") + ", ".join(ad)
    if a["canal"] == "itsm":
        base = (a["url"] or "").rstrip("/")
        n = val("SELECT detail FROM envoi WHERE probleme_id=? AND alerte_id=? AND ok=1 AND quoi='debut'", p["id"], a["id"]) if quoi in ("fin", "rappel") else None
        n = re.search(r"\d+", n or "")
        if quoi in ("fin", "rappel"):
            if not n:
                return "aucun ticket ouvert"
            _post("%s/api/itil/ticket/%s/evenement" % (base, n.group()), dict(nature="suivi", contenu=corps), a["jeton"], a["verifier"])
            return "suivi ajouté au ticket %s" % n.group()
        r = json.loads(_post(base + "/api/itil/ticket", dict(titre="[Supervision] " + p["nom"], contenu=corps, type="incident", urgence=max(1, min(5, p["gravite"])), impact=max(1, min(5, p["gravite"])), source="api"), a["jeton"], a["verifier"]))
        return "ticket %s créé" % r["id"]
    _post(a["url"], dict(evenement=quoi, probleme=p["id"], nom=p["nom"], hote=h.get("nom"), adresse=h.get("adresse"), gravite=p["gravite"], gravite_nom=grav, debut=p["debut"], fin=p["fin"], valeur=p["valeur"], text=corps, content=corps[:1900]), a["jeton"], a["verifier"])
    return "envoyé"


def alerter():
    with tx():
        remasquer()
    n, t = 0, time.time()
    for a in tous("SELECT * FROM alerte WHERE actif=1"):
        deb = ecrire_date(dt.datetime.now() - dt.timedelta(minutes=a["delai"] or 0))
        cible = "" if not a["groupe_hote_id"] else " AND h.groupe_id=%d" % a["groupe_hote_id"]
        # les problèmes antérieurs à la création de l'alerte ne déclenchent pas une rafale d'envois
        for p in tous("SELECT p.* FROM probleme p JOIN hote h ON h.id=p.hote_id WHERE p.gravite>=? AND p.debut>=? AND (p.fin IS NULL OR p.fin>=?)" + cible, int(a["gravite"] or 0), a["cree"], ecrire_date(dt.datetime.now() - dt.timedelta(days=1))):
            env = tous("SELECT * FROM envoi WHERE probleme_id=? AND alerte_id=? ORDER BY id", p["id"], a["id"])
            fait = {q: [e for e in env if e["quoi"] == q] for q in ("debut", "rappel", "fin")}
            reussi = [e for e in fait["debut"] if e["ok"]]
            quoi = None
            if p["fin"] is None and not p["masque"]:
                if not reussi:
                    if p["debut"] <= deb and len(fait["debut"]) < 5 and (not fait["debut"] or t - fait["debut"][-1]["t"] > 60 * 3 ** len(fait["debut"])):
                        quoi = "debut"
                elif a["repeter"] and not p["pris"] and t - max(e["t"] for e in reussi + fait["rappel"]) >= a["repeter"] * 60:
                    quoi = "rappel"
            elif p["fin"] and a["retablissement"] and reussi and not any(e["ok"] for e in fait["fin"]) and len(fait["fin"]) < 3:
                quoi = "fin"
            if quoi:
                try:
                    ok, det = 1, envoyer(a, p, quoi)
                except Exception as e:
                    ok, det = 0, str(e)
                inserer("envoi", dict(probleme_id=p["id"], alerte_id=a["id"], quoi=quoi, date=maintenant(), ok=ok, detail=det[:500], t=t))
                n += 1
    return "%d envoi(s)" % n


# ------------------------------------------------------------------ boucles
def _sonder(e, h, delai):
    try:
        for essai in range(2):
            try:
                RESULTATS.put((e["id"], sondes.mesurer(e, h, delai), time.time(), None))
                return
            except sondes.Echec as x:
                err = str(x)
                if e["sonde"] not in ("http", "zabbix", "dns") or essai:
                    break
        RESULTATS.put((e["id"], None, time.time(), err))
    except Exception as x:
        RESULTATS.put((e["id"], None, time.time(), "Erreur : %s" % x))
    finally:
        with VERROU:
            EN_COURS.discard(e["id"])


def planifier(ex):
    t = time.time()
    dus = tous("SELECT e.*,h.id hid FROM element e JOIN hote h ON h.id=e.hote_id WHERE e.actif=1 AND h.actif=1 AND e.sonde NOT IN ('agent','trappe') AND e.prochain<=? ORDER BY e.prochain LIMIT 500", t)
    if not dus:
        return
    hotes = {h["id"]: h for h in tous("SELECT * FROM hote WHERE actif=1")}
    delai = max(1, min(param("delai_sonde"), 30))
    with tx():
        for e in dus:
            it = max(10, e["intervalle"] or 60)
            # décalage fixe par élément : les mesures sont étalées dans la minute
            executer("UPDATE element SET prochain=? WHERE id=?", (int(t // it) + 1) * it + e["hid"] * 7 % it if e["prochain"] else t + it, e["id"])
    for e in dus:
        with VERROU:
            if e["id"] in EN_COURS:
                continue
            EN_COURS.add(e["id"])
        ex.submit(_sonder, e, hotes[e["hid"]], delai)


def enregistrer(attente=1.0):
    """Écrit les résultats par lots (une seule transaction)."""
    lot = []
    try:
        lot.append(RESULTATS.get(timeout=attente))
        while len(lot) < 500:
            lot.append(RESULTATS.get_nowait())
    except queue.Empty:
        pass
    if lot:
        with tx():
            for r in lot:
                recevoir(*r)
    return len(lot)


def _boucle(f):
    while True:
        try:
            f()
        except Exception:
            traceback.print_exc(file=sys.stderr)
            time.sleep(2)


def demarrer():
    global DEMARRE
    DEMARRE = time.time()
    ex = ThreadPoolExecutor(max(4, min(param("sondes_paralleles"), 128)), "sonde")

    def plan():
        planifier(ex)
        time.sleep(1)
    threading.Thread(target=_boucle, args=(plan,), daemon=True).start()
    threading.Thread(target=_boucle, args=(enregistrer,), daemon=True).start()
    if param("trappe_port"):
        threading.Thread(target=_boucle, args=(ecouter_trappes,), daemon=True).start()


def tendances():
    """Résume les heures passées, puis efface l'historique trop ancien."""
    h = int(time.time() // 3600) * 3600
    dep = val("SELECT max(t) FROM tendance") or 0
    with tx():
        executer("""INSERT OR REPLACE INTO tendance SELECT element_id, t/3600*3600 h, min(v), avg(v), max(v), count(*) FROM mesure WHERE t>=? AND t<? GROUP BY element_id, h""", dep, h)
        executer("DELETE FROM mesure WHERE t<?", int(time.time() - max(1, param("historique_jours")) * 86400))
        executer("DELETE FROM tendance WHERE t<?", int(time.time() - max(1, param("tendances_jours")) * 86400))
    return "fait"


# ------------------------------------------------------------------ données reçues
def reseau_autorise(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        a = getattr(a, "ipv4_mapped", None) or a
    except ValueError:
        return False
    for r in re.split(r"[,;\s]+", param("reseaux_agents")):
        try:
            if r and a in ipaddress.ip_network(r, strict=False):
                return True
        except ValueError:
            pass
    return False


AUTO = {"disque.utilise": [("Disque {CIBLE} presque plein sur {HOTE} : {VALEUR}", "dernier", 0, ">", "90", "85", "4")]}


def recevoir_agent(h, d):
    """Données de l'agent MCIE : {"version":…, "infos":{…}, "valeurs":{"cle":[valeur, "unité", "nom", par_seconde]}}."""
    t, m, n = time.time(), maintenant(), 0
    vals = d.get("valeurs")
    if not isinstance(vals, dict) or len(vals) > 300:
        raise Erreur("Données d'agent invalides.")
    with tx():
        modifier("hote", h["id"], dict(agent_vu=m, agent_version=str(d.get("version") or "")[:40], agent_infos=json.dumps(d.get("infos") or {})[:4000]))
        connus = {e["cible"]: e["id"] for e in tous("SELECT id,cible FROM element WHERE hote_id=? AND sonde='agent'", h["id"])}
        for cle, x in vals.items():
            cle = str(cle)[:200]
            if not isinstance(x, list) or not x:
                continue
            v, unite, nom, sec = (x + ["", "", 0])[:4]
            if cle not in connus:
                if len(connus) >= 400:
                    continue
                connus[cle] = inserer("element", dict(nom=str(nom or cle)[:200], hote_id=h["id"], sonde="agent", cible=cle, unite=str(unite or "")[:20], intervalle=60, valeur_type="nombre" if isinstance(v, (int, float)) else "texte", par_seconde=1 if sec else 0,
                                                      multiplicateur=8 if sec and unite == "bit/s" else None, actif=1, cree=m, modifie=m, decouverte="agent"))
                for dn, f, p, o, s, r, g in AUTO.get(cle.split("[")[0], []):
                    c = re.search(r"\[(.*)\]", cle)
                    inserer("declencheur", dict(nom=dn.replace("{CIBLE}", c.group(1) if c else ""), element_id=connus[cle], fonction=f, periode=p, operateur=o, seuil=s, retour=r, gravite=g, actif=1, etat=0, cree=m, modifie=m))
            if val("SELECT actif FROM element WHERE id=?", connus[cle]):
                recevoir(connus[cle], v, t)
                n += 1
    return n


def _trappe(s, ad):
    try:
        with s:
            s.settimeout(10)
            r = b""
            while len(r) < 13 or len(r) < 13 + struct.unpack("<I", r[5:9])[0]:
                b = s.recv(65536)
                if not b or len(r) > 4 << 20:
                    return
                r += b
            if r[:5] != b"ZBXD\x01" or not reseau_autorise(ad[0]):
                return
            d = json.loads(r[13:13 + struct.unpack("<I", r[5:9])[0]])
            ok = ko = 0
            with tx():
                for x in d.get("data", [])[:1000] if d.get("request") == "sender data" else []:
                    e = un("SELECT e.id FROM element e JOIN hote h ON h.id=e.hote_id WHERE h.nom=? AND h.actif=1 AND e.actif=1 AND e.sonde='trappe' AND e.cible=?", str(x.get("host")), str(x.get("key")))
                    if e:
                        recevoir(e["id"], x.get("value"), time.time())
                        ok += 1
                    else:
                        ko += 1
            rep = json.dumps({"response": "success", "info": "processed: %d; failed: %d; total: %d; seconds spent: 0.001" % (ok, ko, ok + ko)}).encode()
            s.sendall(b"ZBXD\x01" + struct.pack("<II", len(rep), 0) + rep)
    except (OSError, ValueError, struct.error):
        pass
    finally:
        core.fermer()


def ecouter_trappes(port=None):
    with socket.create_server(("0.0.0.0", port or param("trappe_port"))) as srv:
        with ThreadPoolExecutor(16) as ex:
            while True:
                s, ad = srv.accept()
                ex.submit(_trappe, s, ad)


# ------------------------------------------------------------------ découverte
SCAN = {}


def decouvrir(u, plage):
    try:
        r = ipaddress.ip_network(plage.strip(), strict=False)
    except ValueError:
        raise Erreur("Réseau invalide. Exemple : 192.168.1.0/24")
    if r.num_addresses > 1024 or r.version != 4 or not r.is_private:
        raise Erreur("Indiquez un réseau privé IPv4 de 1 024 adresses au maximum (/22).")
    if SCAN.get("cours"):
        raise Erreur("Une découverte est déjà en cours.")
    ips = [str(x) for x in r.hosts()]
    SCAN.clear()
    SCAN.update(cours=True, plage=str(r), total=len(ips), faits=0, trouves=[], date=maintenant())
    journal(u, "découverte du réseau", "hote", None, str(r))

    def une(ip):
        try:
            try:
                rep = sondes.ping(ip, 1, 1)
            except sondes.Echec as e:
                rep = (0, 1, None)
                SCAN["avis"] = str(e)
            ports = [p for p in (22, 80, 443, 445, 3389, 10050) if rep[0] and sondes.tcp(ip, p, 0.6) is not None]
            if not rep[0]:
                ports = [p for p in (22, 80, 443, 445, 3389) if sondes.tcp(ip, p, 0.5) is not None]
            if rep[0] or ports:
                try:
                    nom = socket.gethostbyaddr(ip)[0]
                except OSError:
                    nom = ""
                sn = ""
                try:
                    sn = str(sondes.snmp(ip, "public", "1.3.6.1.2.1.1.5.0", delai=1)[1])
                except (sondes.Echec, OSError):
                    pass
                SCAN["trouves"].append(dict(ip=ip, nom=nom, ports=ports, snmp=sn, temps=round(rep[2], 1) if rep[2] else None))
        finally:
            SCAN["faits"] += 1

    def tout():
        try:
            with ThreadPoolExecutor(48) as ex:
                list(ex.map(une, ips))
        finally:
            SCAN["cours"] = False
    threading.Thread(target=tout, daemon=True).start()


def interfaces_snmp(h):
    """Interfaces d'un équipement : {numéro: (nom, état)}."""
    a = (h["adresse"], h["snmp_communaute"])
    k = dict(version=h["snmp_version"] or "2c", port=h["snmp_port"] or 161)
    noms = {}
    if k["version"] != "1":
        try:
            noms = sondes.snmp_parcours(*a, "1.3.6.1.2.1.31.1.1.1.1", **k)
        except sondes.Echec:
            pass
    noms = noms or sondes.snmp_parcours(*a, "1.3.6.1.2.1.2.2.1.2", **k)
    etats = sondes.snmp_parcours(*a, "1.3.6.1.2.1.2.2.1.8", **k)
    return {i: (str(n), etats.get(i) == 1) for i, n in noms.items()}
