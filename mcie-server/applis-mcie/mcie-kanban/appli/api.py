# -*- coding: utf-8 -*-
"""MCIE Kanban : projets, tableau, tâches, automatismes, analyses."""
import csv
import datetime as dt
import io
import re
import secrets
import time

from mcsocle import core, documents
from mcsocle import registre as S
from mcsocle.core import Erreur, ecrire_date, executer, groupes_de, inserer, lire_date, maintenant, modifier, nom_de, notifier, param, sans_accent, tous, tx, un, val
from mcsocle.objets import _cellule, nom_ref
from mcsocle.server import Brut, route

from .schema import COULEURS, MODELES

LIRE, AGIR, GERER = 1, 2, 3
ROLES = {"lecteur": LIRE, "membre": AGIR, "gerant": GERER}
PRIO = {0: "Basse", 1: "Normale", 2: "Haute", 3: "Urgente"}
LIENS = {"lie": ("est liée à", "est liée à"), "bloque": ("bloque", "est bloquée par"), "double": ("est un doublon de", "a pour doublon"), "parent": ("est une partie de", "a pour partie")}
REPET = {"jour": 1, "semaine": 7, "quinzaine": 14, "mois": 30}


# ------------------------------------------------------------------ droits
def niveau(u, pid):
    if u["profil"] == "admin":
        return GERER
    p = un("SELECT proprietaire_id FROM projet WHERE id=?", pid)
    if not p:
        return 0
    if p["proprietaire_id"] == u["id"]:
        return GERER
    r = tous("SELECT role FROM projet_membre WHERE projet_id=? AND (utilisateur_id=? OR groupe_id IN (SELECT groupe_id FROM membre WHERE utilisateur_id=?))", pid, u["id"], u["id"])
    return max([ROLES.get(x["role"], 0) for x in r], default=0)


def projet(u, pid, mini=LIRE):
    p = un("SELECT * FROM projet WHERE id=?", int(pid))
    n = niveau(u, int(pid)) if p else 0
    if not n:
        raise Erreur("Projet introuvable.", 404)
    if n < mini:
        raise Erreur("Votre rôle dans ce projet ne le permet pas.", 403)
    if mini == AGIR and p["archive"]:
        raise Erreur("Ce projet est archivé.")
    p["niveau"] = n
    return p


def tache(u, tid, mini=LIRE):
    t = un("SELECT * FROM tache WHERE id=?", int(tid))
    if not t:
        raise Erreur("Tâche introuvable.", 404)
    try:
        t["_projet"] = projet(u, t["projet_id"], mini)
    except Erreur as e:
        raise Erreur("Tâche introuvable." if e.code == 404 else str(e), e.code)
    return t


def mes_projets(u, archives=False):
    a = 1 if archives else 0
    if u["profil"] == "admin":
        return tous("SELECT * FROM projet WHERE archive=? ORDER BY sansaccent(nom)", a)
    return tous("""SELECT * FROM projet WHERE archive=? AND (proprietaire_id=? OR id IN (SELECT projet_id FROM projet_membre WHERE utilisateur_id=? OR groupe_id IN
                   (SELECT groupe_id FROM membre WHERE utilisateur_id=?))) ORDER BY sansaccent(nom)""", a, u["id"], u["id"], u["id"])


def personnes(pid):
    """Personnes du projet, directement ou par un groupe."""
    ids = {val("SELECT proprietaire_id FROM projet WHERE id=?", pid)}
    for m in tous("SELECT * FROM projet_membre WHERE projet_id=?", pid):
        ids |= {m["utilisateur_id"]} if m["utilisateur_id"] else {x["utilisateur_id"] for x in tous("SELECT utilisateur_id FROM membre WHERE groupe_id=?", m["groupe_id"])}
    ids.discard(None)
    if not ids:
        return []
    r = tous("SELECT id,login,nom,prenom FROM utilisateur WHERE actif=1 AND id IN (%s) ORDER BY sansaccent(nom)" % ",".join(map(str, ids)))
    return [dict(id=x["id"], login=x["login"], nom=nom_de(x)) for x in r]


def trace(u, pid, tid, texte):
    inserer("activite", dict(projet_id=pid, tache_id=tid, auteur_id=u["id"] if u else None, date=maintenant(), texte=texte[:500]))


def prevenir(u, uid, t, texte):
    if uid and uid != u["id"]:
        notifier(uid, "%s · #%d %s" % (texte, t["id"], t["titre"][:100]), "tache/%d" % t["id"], "[%s #%d] %s" % ("MCIE Kanban", t["id"], texte), "%s par %s.\n\nTâche n° %d : %s" % (texte, nom_de(u), t["id"], t["titre"]))


# ------------------------------------------------------------------ projets
@route("GET", "projets")
def projets(h, u, q, x):
    r = mes_projets(u, q.get("archives") == "1")
    auj = maintenant()[:10]
    for p in r:
        p.pop("jeton")
        p["niveau"] = niveau(u, p["id"])
        p.update(un("SELECT count(*) total, coalesce(sum(ouverte),0) ouvertes, coalesce(sum(ouverte=1 AND echeance<>'' AND substr(echeance,1,10)<?),0) retard FROM tache WHERE projet_id=?", auj, p["id"]))
        p["proprietaire"] = nom_ref("utilisateur", p["proprietaire_id"])
    return r


def _champs_projet(x):
    d = {}
    if "nom" in x:
        d["nom"] = str(x["nom"]).strip()[:150]
        if not d["nom"]:
            raise Erreur("Donnez un nom au projet.")
    if "description" in x:
        d["description"] = str(x["description"] or "")[:20000]
    if "couleur" in x:
        d["couleur"] = x["couleur"] if x["couleur"] in COULEURS else "bleu"
    for k in ("debut", "fin"):
        if k in x:
            d[k] = ecrire_date(lire_date(x[k]))[:10] if x[k] else None
    return d


@route("POST", "projets")
def projet_creer(h, u, q, x):
    if u["profil"] == "utilisateur" and not param("tous_creent"):
        raise Erreur("Seuls les créateurs de projets peuvent ouvrir un projet.", 403)
    d = _champs_projet(x)
    if not d.get("nom"):
        raise Erreur("Donnez un nom au projet.")
    m = maintenant()
    with tx():
        i = inserer("projet", dict(d, proprietaire_id=u["id"], cree=m, modifie=m))
        copie = projet(u, x["copie"], LIRE) if x.get("copie") else None
        if copie:
            for t, cols in (("colonne", "nom,position,limite,description"), ("couloir", "nom,position"), ("categorie", "nom,couleur")):
                executer("INSERT INTO %s(projet_id,%s) SELECT ?,%s FROM %s WHERE projet_id=? ORDER BY id" % (t, cols, cols, t), i, copie["id"])
        else:
            for n, c in enumerate(MODELES.get(x.get("modele"), MODELES["complet"])):
                inserer("colonne", dict(projet_id=i, nom=c, position=n, limite=0))
            inserer("couloir", dict(projet_id=i, nom="Général", position=0))
        trace(u, i, None, "a créé le projet")
        core.journal(u, "projet créé", "projet", i, d["nom"])
    return dict(id=i)


@route("PUT", r"projets/(\d+)")
def projet_maj(h, u, q, x, i):
    p = projet(u, i, GERER)
    d = _champs_projet(x)
    if "archive" in x:
        d["archive"] = 1 if x["archive"] else 0
        core.journal(u, "projet archivé" if d["archive"] else "projet réactivé", "projet", p["id"], p["nom"])
    if "public" in x:
        d["jeton"] = secrets.token_urlsafe(24) if x["public"] else None
        core.journal(u, "lien public créé" if x["public"] else "lien public supprimé", "projet", p["id"], p["nom"])
    modifier("projet", p["id"], dict(d, modifie=maintenant()))
    return dict(ok=True)


@route("DELETE", r"projets/(\d+)")
def projet_suppr(h, u, q, x, i):
    p = projet(u, i, GERER)
    if not p["archive"]:
        raise Erreur("Archivez d'abord le projet.")
    with tx():
        for t in tous("SELECT id FROM tache WHERE projet_id=?", p["id"]):
            _supprimer_tache(t["id"])
        for t in ("projet_membre", "colonne", "couloir", "categorie", "activite", "automate", "mouvement"):
            executer("DELETE FROM %s WHERE projet_id=?" % t, p["id"])
        executer("DELETE FROM projet WHERE id=?", p["id"])
        core.journal(u, "projet supprimé", "projet", p["id"], p["nom"])
    return dict(ok=True)


def _structure(p):
    i = p["id"]
    return dict(colonnes=tous("SELECT * FROM colonne WHERE projet_id=? ORDER BY position,id", i), couloirs=tous("SELECT * FROM couloir WHERE projet_id=? ORDER BY position,id", i),
                categories=tous("SELECT * FROM categorie WHERE projet_id=? ORDER BY sansaccent(nom)", i))


@route("GET", r"projets/(\d+)")
def projet_lire(h, u, q, x, i):
    p = projet(u, i)
    if p["niveau"] < GERER:
        p.pop("jeton")
    p.update(_structure(p), personnes=personnes(p["id"]), proprietaire=nom_ref("utilisateur", p["proprietaire_id"]))
    p["etiquettes"] = [r["nom"] for r in tous("SELECT DISTINCT e.nom FROM etiquette e JOIN tache t ON t.id=e.tache_id WHERE t.projet_id=? ORDER BY 1", p["id"])]
    p["membres"] = [dict(m, nom=nom_ref("utilisateur", m["utilisateur_id"]) or nom_ref("groupe", m["groupe_id"])) for m in tous("SELECT * FROM projet_membre WHERE projet_id=? ORDER BY id", p["id"])]
    p["automates"] = tous("SELECT * FROM automate WHERE projet_id=? ORDER BY id", p["id"])
    return p


@route("POST", r"projets/(\d+)/(colonne|couloir|categorie|membre|automate)")
def projet_partie(h, u, q, x, i, quoi):
    """Ajoute, modifie, déplace ou supprime une colonne, un couloir, une catégorie, un membre ou un automatisme."""
    p = projet(u, i, GERER)
    pid, n = p["id"], int(x.get("id") or 0)
    table = "projet_membre" if quoi == "membre" else quoi
    if n and not val("SELECT 1 FROM %s WHERE id=? AND projet_id=?" % table, n, pid):
        raise Erreur("Élément introuvable.", 404)
    with tx():
        if x.get("supprimer"):
            if quoi in ("colonne", "couloir"):
                if val("SELECT count(*) FROM %s WHERE projet_id=?" % quoi, pid) < 2:
                    raise Erreur("Il en faut au moins un.")
                if val("SELECT count(*) FROM tache WHERE %s_id=?" % quoi, n):
                    raise Erreur("Déplacez d'abord les tâches qu'elle contient, y compris les tâches fermées." if quoi == "colonne" else "Déplacez d'abord les tâches qu'il contient, y compris les tâches fermées.")
                executer("DELETE FROM automate WHERE colonne_id=? AND ?='colonne'", n, quoi)
            if quoi == "categorie":
                executer("UPDATE tache SET categorie_id=NULL WHERE categorie_id=?", n)
            executer("DELETE FROM %s WHERE id=?" % table, n)
        elif quoi == "membre":
            uid, gid = int(x.get("utilisateur_id") or 0) or None, int(x.get("groupe_id") or 0) or None
            if x.get("role") not in ROLES:
                raise Erreur("Choisissez un rôle.")
            if n:
                modifier(table, n, dict(role=x["role"]))
            else:
                if not (uid and val("SELECT 1 FROM utilisateur WHERE id=? AND actif=1", uid)) and not (gid and val("SELECT 1 FROM groupe WHERE id=?", gid)):
                    raise Erreur("Choisissez une personne ou un groupe.")
                executer("DELETE FROM projet_membre WHERE projet_id=? AND utilisateur_id IS ? AND groupe_id IS ?", pid, uid, None if uid else gid)
                inserer(table, dict(projet_id=pid, utilisateur_id=uid, groupe_id=None if uid else gid, role=x["role"]))
                if uid and uid != u["id"]:
                    notifier(uid, "Vous participez au projet « %s »" % p["nom"], "projet/%d" % pid)
        elif quoi == "automate":
            col = int(x.get("colonne_id") or 0) or None
            if x.get("evenement") not in ("colonne", "creation", "fermeture") or x.get("action") not in ("assigner", "moi", "couleur", "categorie", "fermer", "priorite"):
                raise Erreur("Choisissez un événement et une action.")
            if x["evenement"] == "colonne" and not val("SELECT 1 FROM colonne WHERE id=? AND projet_id=?", col, pid):
                raise Erreur("Choisissez une colonne.")
            v = str(x.get("valeur") or "")
            if x["action"] == "couleur" and v not in COULEURS or x["action"] == "priorite" and v not in ("0", "1", "2", "3") or x["action"] == "assigner" and v not in [str(z["id"]) for z in personnes(pid)] or \
                    x["action"] == "categorie" and not val("SELECT 1 FROM categorie WHERE id=? AND projet_id=?", v, pid):
                raise Erreur("Choisissez la valeur à appliquer.")
            inserer(table, dict(projet_id=pid, evenement=x["evenement"], colonne_id=col, action=x["action"], valeur=v))
        elif x.get("sens") and n:
            l = [r["id"] for r in tous("SELECT id FROM %s WHERE projet_id=? ORDER BY position,id" % quoi, pid)]
            k = l.index(n)
            j = k + (1 if int(x["sens"]) > 0 else -1)
            if 0 <= j < len(l):
                l[k], l[j] = l[j], l[k]
            for pos, r in enumerate(l):
                modifier(quoi, r, dict(position=pos))
        else:
            d = dict(nom=str(x.get("nom") or "").strip()[:100])
            if not d["nom"]:
                raise Erreur("Donnez un nom.")
            if quoi == "colonne":
                d["limite"] = max(0, int(x.get("limite") or 0))
            if quoi == "categorie":
                d["couleur"] = x.get("couleur") if x.get("couleur") in COULEURS else "gris"
            if n:
                modifier(quoi, n, d)
            else:
                if quoi != "categorie":
                    d["position"] = (val("SELECT max(position) FROM %s WHERE projet_id=?" % quoi, pid) or 0) + 1
                n = inserer(quoi, dict(d, projet_id=pid))
        modifier("projet", pid, dict(modifie=maintenant()))
    return dict(id=n)


# ------------------------------------------------------------------ recherche de tâches
def _dates(col, v):
    """« aujourdhui », « demain », « semaine », « retard », « aucune », « <2026-12-31 », « >=01/02/2027 »."""
    j = dt.date.today()
    v = v.lower().replace("’", "").replace("'", "")
    if v in ("retard", "depassee"):
        return "(t.%s<>'' AND substr(t.%s,1,10)<? AND t.ouverte=1)" % (col, col), [j.isoformat()]
    if v == "aucune":
        return "coalesce(t.%s,'')=''" % col, []
    if v == "semaine":
        a = j - dt.timedelta(j.weekday())
        return "substr(t.%s,1,10) BETWEEN ? AND ?" % col, [a.isoformat(), (a + dt.timedelta(6)).isoformat()]
    m = re.match(r"(<=|>=|<|>)?(.*)", v)
    op, d = m.group(1) or "=", {"aujourdhui": j, "demain": j + dt.timedelta(1), "hier": j - dt.timedelta(1)}.get(m.group(2)) or lire_date(m.group(2)).date()
    return "(t.%s<>'' AND substr(t.%s,1,10)%s?)" % (col, col, op), [d.isoformat()]


def filtrer(u, texte, pid=None, defaut="ouverte"):
    ids = [pid] if pid else [p["id"] for p in mes_projets(u)]
    ou, a, statut = ["t.projet_id IN (%s)" % (",".join(map(str, ids)) or "0")], [], defaut
    par = {}
    for brut in re.findall(r'(?:[\wéèà]+:)?"[^"]*"|\S+', texte or ""):
        m = re.match(r"([\wéèà]+):(.*)", brut)
        k, v = (sans_accent(m.group(1)), m.group(2).strip('"')) if m else ("", brut.strip('"'))
        w = "%" + sans_accent(v) + "%"
        if k in ("statut", "status"):
            statut = {"ouvert": "ouverte", "ouverte": "ouverte", "open": "ouverte", "ferme": "fermee", "fermee": "fermee", "closed": "fermee"}.get(sans_accent(v), "toutes")
        elif k in ("responsable", "assignee"):
            if v in ("moi", "me"):
                r = ("t.responsable_id=?", [u["id"]])
            elif v in ("personne", "nobody"):
                r = ("t.responsable_id IS NULL", [])
            else:
                r = ("t.responsable_id IN (SELECT id FROM utilisateur WHERE login LIKE ? OR sansaccent(coalesce(prenom,'')||' '||coalesce(nom,'')) LIKE ?)", [w, w])
            par.setdefault(k, []).append(r)
        elif k in ("echeance", "due"):
            par.setdefault("e" + v[:1], []).append(_dates("echeance", v))
        elif k in ("creee", "created", "modifiee", "modified"):
            par.setdefault(k + v[:1], []).append(_dates("cree" if k in ("creee", "created") else "modifie", v))
        elif k in ("couleur", "color"):
            par.setdefault("c", []).append(("t.couleur=?", [sans_accent(v)]))
        elif k in ("categorie", "category"):
            par.setdefault("k", []).append(("t.categorie_id IN (SELECT id FROM categorie WHERE sansaccent(nom) LIKE ?)", [w]))
        elif k in ("etiquette", "tag"):
            par.setdefault("t" + v, []).append(("t.id IN (SELECT tache_id FROM etiquette WHERE sansaccent(nom)=?)", [sans_accent(v)]))
        elif k in ("colonne", "column"):
            par.setdefault("o", []).append(("t.colonne_id IN (SELECT id FROM colonne WHERE sansaccent(nom) LIKE ?)", [w]))
        elif k in ("projet", "project"):
            par.setdefault("p", []).append(("t.projet_id IN (SELECT id FROM projet WHERE sansaccent(nom) LIKE ?)", [w]))
        elif k in ("priorite", "priority"):
            n = {"basse": 0, "normale": 1, "haute": 2, "urgente": 3}.get(sans_accent(v), v)
            par.setdefault("r", []).append(("t.priorite=?", [n]))
        elif re.fullmatch(r"#\d+", brut):
            ou.append("t.id=?")
            a.append(int(brut[1:]))
        else:
            w = "%" + sans_accent(brut.strip('"')) + "%"
            ou.append("(sansaccent(t.titre) LIKE ? OR sansaccent(t.description) LIKE ? OR sansaccent(t.reference) LIKE ?)")
            a += [w, w, w]
    for l in par.values():                                 # même mot-clé répété = l'un ou l'autre
        ou.append("(%s)" % " OR ".join(r[0] for r in l))
        a += [y for r in l for y in r[1]]
    if statut != "toutes":
        ou.append("t.ouverte=%d" % (statut == "ouverte"))
    return " AND ".join(ou), a


def lister(u, texte, pid=None, defaut="ouverte", tri="t.position", limite=2000):
    ou, a = filtrer(u, texte, pid, defaut)
    r = tous("""SELECT t.*,p.nom projet,c.nom colonne,k.nom categorie,k.couleur categorie_couleur,(SELECT count(*) FROM commentaire x WHERE x.tache_id=t.id) commentaires,
                (SELECT count(*) FROM sous_tache x WHERE x.tache_id=t.id) sous,(SELECT count(*) FROM sous_tache x WHERE x.tache_id=t.id AND x.etat=2) sous_faites,
                (SELECT count(*) FROM document x WHERE x.objet='tache' AND x.objet_id=t.id) documents,(SELECT group_concat(nom,'|') FROM etiquette e WHERE e.tache_id=t.id) etiquettes
                FROM tache t JOIN projet p ON p.id=t.projet_id LEFT JOIN colonne c ON c.id=t.colonne_id LEFT JOIN categorie k ON k.id=t.categorie_id WHERE %s ORDER BY %s LIMIT %d""" % (ou, tri, limite), *a)
    noms, auj = {}, maintenant()[:10]
    for t in r:
        if t["responsable_id"] not in noms:
            noms[t["responsable_id"]] = nom_ref("utilisateur", t["responsable_id"])
        t["responsable"] = noms[t["responsable_id"]]
        t["etiquettes"] = (t["etiquettes"] or "").split("|") if t["etiquettes"] else []
        t["retard"] = bool(t["ouverte"] and t["echeance"] and t["echeance"][:10] < auj)
        t["description"] = (t["description"] or "")[:300]
    return r


@route("GET", r"projets/(\d+)/tableau")
def tableau(h, u, q, x, i):
    p = projet(u, i)
    return dict(_structure(p), id=p["id"], nom=p["nom"], archive=p["archive"], niveau=p["niveau"], personnes=personnes(p["id"]), taches=lister(u, q.get("q"), p["id"]),
                comptes={r["colonne_id"]: r["n"] for r in tous("SELECT colonne_id,count(*) n FROM tache WHERE projet_id=? AND ouverte=1 GROUP BY colonne_id", p["id"])})


@route("GET", "taches")
def taches(h, u, q, x):
    tri = {"echeance": "coalesce(nullif(t.echeance,''),'9999')", "priorite": "t.priorite DESC", "modifie": "t.modifie DESC", "id": "t.id DESC", "titre": "sansaccent(t.titre)"}.get(q.get("tri"), "coalesce(nullif(t.echeance,''),'9999'), t.priorite DESC")
    return lister(u, q.get("q"), int(q["projet"]) if q.get("projet") and projet(u, q["projet"]) else None, tri=tri)


@route("GET", "taches/csv")
def taches_csv(h, u, q, x):
    pid = projet(u, q["projet"])["id"] if q.get("projet") else None
    s = io.StringIO()
    w = csv.writer(s, delimiter=";", lineterminator="\r\n")
    w.writerow(["N°", "Titre", "Projet", "Colonne", "État", "Responsable", "Priorité", "Catégorie", "Étiquettes", "Début", "Échéance", "Estimé (h)", "Passé (h)", "Créée le", "Fermée le", "Description"])
    for t in lister(u, q.get("q"), pid, "toutes", "t.id", 100000):
        w.writerow([_cellule(v) for v in (t["id"], t["titre"], t["projet"], t["colonne"], "Ouverte" if t["ouverte"] else "Fermée", t["responsable"], PRIO.get(t["priorite"]), t["categorie"], ", ".join(t["etiquettes"]), t["debut"], t["echeance"],
                                          t["estime"], t["passe"], t["cree"], t["clos"], t["description"])])
    return Brut(("\ufeff" + s.getvalue()).encode(), "text/csv; charset=utf-8", "mcie-kanban-taches.csv")


@route("POST", r"projets/(\d+)/import")
def taches_import(h, u, q, x, i):
    """Import CSV : colonnes Titre (obligatoire), Colonne, Responsable, Échéance, Priorité, Catégorie, Étiquettes, Description."""
    p = projet(u, i, AGIR)
    txt = str(x.get("texte") or "").lstrip("\ufeff")
    tete = txt.split("\n", 1)[0]
    l = list(csv.reader(io.StringIO(txt), delimiter=max(";,\t", key=tete.count)))
    if len(l) < 2 or len(l) > 5001:
        raise Erreur("Fichier vide, ou plus de 5 000 lignes.")
    ent = [sans_accent(c).strip() for c in l[0]]
    trouver = lambda *n: next((ent.index(k) for k in n if k in ent), None)
    c = dict(titre=trouver("titre", "title", "nom", "name"), colonne=trouver("colonne", "column", "list", "liste"), resp=trouver("responsable", "assignee", "assignee username"), ech=trouver("echeance", "due date"),
             prio=trouver("priorite", "priority"), cat=trouver("categorie", "category"), eti=trouver("etiquettes", "tags", "labels"), desc=trouver("description"))
    if c["titre"] is None:
        raise Erreur("Colonne « Titre » introuvable.")
    st, gens, n, err = _structure(p), personnes(p["id"]), 0, []
    with tx():
        for num, r in enumerate(l[1:], 2):
            g = lambda k: r[c[k]].strip() if c[k] is not None and c[k] < len(r) else ""
            if not g("titre"):
                continue
            try:
                cat = next((k["id"] for k in st["categories"] if sans_accent(k["nom"]) == sans_accent(g("cat"))), None)
                creer_tache(u, p, dict(titre=g("titre"), description=g("desc"), echeance=g("ech") or None, categorie_id=cat, etiquettes=re.split(r"[,|]", g("eti")),
                                       colonne_id=next((k["id"] for k in st["colonnes"] if sans_accent(k["nom"]) == sans_accent(g("colonne"))), None),
                                       responsable_id=next((k["id"] for k in gens if sans_accent(g("resp")) in (k["login"].lower(), sans_accent(k["nom"]))), None),
                                       priorite={"basse": 0, "haute": 2, "urgente": 3}.get(sans_accent(g("prio")), 1)))
                n += 1
            except Erreur as e:
                err.append("Ligne %d : %s" % (num, e))
    return dict(crees=n, erreurs=err[:50])


# ------------------------------------------------------------------ tâches
def _valider(p, x, t=None):
    d = {}
    if "titre" in x or not t:
        d["titre"] = re.sub(r"\s+", " ", str(x.get("titre") or "")).strip()[:300]
        if not d["titre"]:
            raise Erreur("Donnez un titre à la tâche.")
    if "description" in x:
        d["description"] = str(x["description"] or "")[:200000]
    if "couleur" in x:
        if x["couleur"] not in COULEURS:
            raise Erreur("Couleur inconnue.")
        d["couleur"] = x["couleur"]
    if "priorite" in x:
        d["priorite"] = min(max(int(x["priorite"] or 0), 0), 3)
    for k in ("debut", "echeance"):
        if k in x:
            v = lire_date(x[k]) if x[k] else None
            d[k] = (ecrire_date(v)[:16] if v.hour or v.minute else ecrire_date(v)[:10]) if v else None
    for k in ("estime", "passe"):
        if k in x:
            d[k] = round(max(0.0, float(str(x[k] or 0).replace(",", "."))), 2)
    if "reference" in x:
        d["reference"] = str(x["reference"] or "").strip()[:100]
    if "repetition" in x:
        d["repetition"] = x["repetition"] if x["repetition"] in REPET else None
    if "categorie_id" in x:
        d["categorie_id"] = int(x["categorie_id"] or 0) or None
        if d["categorie_id"] and not val("SELECT 1 FROM categorie WHERE id=? AND projet_id=?", d["categorie_id"], p["id"]):
            raise Erreur("Catégorie inconnue dans ce projet.")
    if "responsable_id" in x:
        d["responsable_id"] = int(x["responsable_id"] or 0) or None
        if d["responsable_id"] and d["responsable_id"] not in [z["id"] for z in personnes(p["id"])]:
            raise Erreur("Cette personne ne participe pas au projet.")
    a, b = d.get("debut", (t or {}).get("debut")), d.get("echeance", (t or {}).get("echeance"))
    if a and b and a[:10] > b[:10]:
        raise Erreur("L'échéance est avant la date de début.")
    return d


def _etiquettes(tid, l):
    executer("DELETE FROM etiquette WHERE tache_id=?", tid)
    for e in l if isinstance(l, list) else str(l or "").split(","):
        e = str(e).replace("|", " ").strip()[:50]
        if e:
            executer("INSERT OR IGNORE INTO etiquette VALUES(?,?)", tid, e)


def _automates(u, t, evenement, col=None):
    d = {}
    for a in tous("SELECT * FROM automate WHERE projet_id=? AND evenement=? ORDER BY id", t["projet_id"], evenement):
        if evenement == "colonne" and a["colonne_id"] != col:
            continue
        v = a["valeur"]
        if a["action"] == "moi":
            if u["id"] in [z["id"] for z in personnes(t["projet_id"])]:
                d["responsable_id"] = u["id"]
        elif a["action"] == "assigner":
            d["responsable_id"] = int(v)
        elif a["action"] == "couleur":
            d["couleur"] = v
        elif a["action"] == "priorite":
            d["priorite"] = int(v)
        elif a["action"] == "categorie":
            d["categorie_id"] = int(v)
        elif a["action"] == "fermer" and evenement != "fermeture":
            d["_fermer"] = True
    fermer = d.pop("_fermer", False)
    if d:
        modifier("tache", t["id"], d)
        if d.get("responsable_id") and d["responsable_id"] != t["responsable_id"]:
            prevenir(u, d["responsable_id"], t, "Tâche qui vous est attribuée")
    if fermer:
        etat(u, un("SELECT * FROM tache WHERE id=?", t["id"]), False)


def creer_tache(u, p, x):
    d = _valider(p, x)
    st = _structure(p)
    col, cou = int(x.get("colonne_id") or 0) or st["colonnes"][0]["id"], int(x.get("couloir_id") or 0) or st["couloirs"][0]["id"]
    if col not in [c["id"] for c in st["colonnes"]] or cou not in [c["id"] for c in st["couloirs"]]:
        raise Erreur("Colonne ou couloir inconnu.")
    m = maintenant()
    with tx():
        i = inserer("tache", dict(dict(couleur="bleu", priorite=1), **d, projet_id=p["id"], colonne_id=col, couloir_id=cou, createur_id=u["id"], cree=m, modifie=m, deplace=m, ouverte=1,
                                  position=(val("SELECT max(position) FROM tache WHERE colonne_id=?", col) or 0) + 1))
        if x.get("etiquettes"):
            _etiquettes(i, x["etiquettes"])
        inserer("mouvement", dict(tache_id=i, projet_id=p["id"], colonne_id=col, date=m))
        t = un("SELECT * FROM tache WHERE id=?", i)
        trace(u, p["id"], i, "a créé la tâche")
        prevenir(u, d.get("responsable_id"), t, "Tâche qui vous est attribuée")
        _automates(u, t, "creation")
    return i


@route("POST", r"projets/(\d+)/tache")
def tache_creer(h, u, q, x, i):
    return dict(id=creer_tache(u, projet(u, i, AGIR), x))


@route("GET", r"taches/(\d+)")
def tache_lire(h, u, q, x, i):
    t = tache(u, i)
    p = t.pop("_projet")
    t.update(projet=p["nom"], niveau=p["niveau"], archive=p["archive"], structure=_structure(p), personnes=personnes(p["id"]), responsable=nom_ref("utilisateur", t["responsable_id"]), createur=nom_ref("utilisateur", t["createur_id"]),
             colonne=val("SELECT nom FROM colonne WHERE id=?", t["colonne_id"]), etiquettes=[e["nom"] for e in tous("SELECT nom FROM etiquette WHERE tache_id=? ORDER BY 1", t["id"])],
             retard=bool(t["ouverte"] and t["echeance"] and t["echeance"][:10] < maintenant()[:10]))
    t["sous_taches"] = [dict(s, responsable=nom_ref("utilisateur", s["responsable_id"]), en_cours=bool(s["chrono"]), depuis=round(time.time() - s["chrono"]) if s["chrono"] else 0) for s in tous("SELECT * FROM sous_tache WHERE tache_id=? ORDER BY position,id", t["id"])]
    t["fil"] = [dict(c, auteur=nom_ref("utilisateur", c["auteur_id"]), mien=c["auteur_id"] == u["id"]) for c in tous("SELECT * FROM commentaire WHERE tache_id=? ORDER BY id", t["id"])]
    vus = {p["id"] for p in mes_projets(u) + mes_projets(u, True)}
    t["liens"] = []
    for l in tous("SELECT * FROM lien WHERE a=? OR b=?", t["id"], t["id"]):
        o = un("SELECT id,titre,ouverte,projet_id FROM tache WHERE id=?", l["b"] if l["a"] == t["id"] else l["a"])
        if o and o["projet_id"] in vus:
            t["liens"].append(dict(o, lien=l["id"], type=LIENS[l["type"]][0 if l["a"] == t["id"] else 1]))
    t["liens_web"] = tous("SELECT * FROM lien_web WHERE tache_id=?", t["id"])
    t["documents"] = [dict(d, auteur=nom_ref("utilisateur", d["auteur_id"])) for d in documents.liste(u, "tache", t["id"])]
    t["activite"] = [dict(a, auteur=nom_ref("utilisateur", a["auteur_id"])) for a in tous("SELECT * FROM activite WHERE tache_id=? ORDER BY id DESC LIMIT 60", t["id"])]
    return t


LIB = {"titre": "le titre", "description": "la description", "couleur": "la couleur", "priorite": "la priorité", "debut": "le début", "echeance": "l'échéance", "estime": "le temps estimé", "passe": "le temps passé", "reference": "la référence", "repetition": "la répétition",
       "categorie_id": "la catégorie", "responsable_id": "le responsable"}


@route("PUT", r"taches/(\d+)")
def tache_maj(h, u, q, x, i):
    t = tache(u, i, AGIR)
    p = t.pop("_projet")
    d = {k: v for k, v in _valider(p, x, t).items() if (t[k] or None) != (v or None)}
    with tx():
        if d:
            if "echeance" in d:
                d["rappel"] = None
            modifier("tache", t["id"], dict(d, modifie=maintenant()))
            trace(u, p["id"], t["id"], "a modifié " + ", ".join(LIB[k] for k in d if k in LIB))
            if d.get("responsable_id"):
                prevenir(u, d["responsable_id"], t, "Tâche qui vous est attribuée")
        if "etiquettes" in x:
            _etiquettes(t["id"], x["etiquettes"])
        if x.get("colonne_id") or x.get("couloir_id"):
            deplacer(u, un("SELECT * FROM tache WHERE id=?", t["id"]), int(x.get("colonne_id") or t["colonne_id"]), int(x.get("couloir_id") or t["couloir_id"]), None)
    return dict(ok=True)


def deplacer(u, t, col, cou, avant):
    pid = t["projet_id"]
    c = un("SELECT * FROM colonne WHERE id=? AND projet_id=?", col, pid)
    if not c or not val("SELECT 1 FROM couloir WHERE id=? AND projet_id=?", cou, pid):
        raise Erreur("Colonne ou couloir inconnu.")
    change = col != t["colonne_id"]
    if change and c["limite"] and t["ouverte"] and val("SELECT count(*) FROM tache WHERE colonne_id=? AND ouverte=1", col) >= c["limite"]:
        raise Erreur("La colonne « %s » a atteint sa limite de %d tâches." % (c["nom"], c["limite"]))
    if not change and cou == t["couloir_id"] and avant is None:
        return
    l = [r["id"] for r in tous("SELECT id FROM tache WHERE colonne_id=? AND couloir_id=? AND ouverte=1 AND id<>? ORDER BY position,id", col, cou, t["id"])]
    l.insert(l.index(avant) if avant in l else len(l), t["id"])
    m = maintenant()
    for n, r in enumerate(l):
        executer("UPDATE tache SET position=? WHERE id=?", n + 1, r)
    modifier("tache", t["id"], dict(colonne_id=col, couloir_id=cou, modifie=m, **({"deplace": m} if change else {})))
    if change:
        inserer("mouvement", dict(tache_id=t["id"], projet_id=pid, colonne_id=col, date=m))
        trace(u, pid, t["id"], "a déplacé la tâche vers « %s »" % c["nom"])
        prevenir(u, t["responsable_id"], t, "Déplacée vers « %s »" % c["nom"])
        _automates(u, dict(t, colonne_id=col), "colonne", col)


@route("POST", r"taches/(\d+)/deplacer")
def tache_deplacer(h, u, q, x, i):
    t = tache(u, i, AGIR)
    with tx():
        deplacer(u, t, int(x.get("colonne_id") or t["colonne_id"]), int(x.get("couloir_id") or t["couloir_id"]), int(x.get("avant") or 0))
    return dict(ok=True)


def etat(u, t, ouverte):
    if bool(t["ouverte"]) == ouverte:
        return
    m = maintenant()
    modifier("tache", t["id"], dict(ouverte=int(ouverte), clos=None if ouverte else m, modifie=m))
    if not ouverte:
        executer("UPDATE sous_tache SET passe=coalesce(passe,0)+round((?-chrono)/3600.0,2), chrono=NULL WHERE tache_id=? AND chrono IS NOT NULL", time.time(), t["id"])
    trace(u, t["projet_id"], t["id"], "a rouvert la tâche" if ouverte else "a fermé la tâche")
    prevenir(u, t["createur_id"], t, "Tâche rouverte" if ouverte else "Tâche terminée")
    if not ouverte:
        _automates(u, t, "fermeture")
        if t["repetition"] in REPET:                       # tâche répétée : la suivante est créée, échéance décalée
            n = dt.timedelta(REPET[t["repetition"]])
            dec = lambda v: (ecrire_date(max(lire_date(v) + n, dt.datetime.combine(dt.date.today(), dt.time()))))[:len(v)] if v else None
            p = un("SELECT * FROM projet WHERE id=?", t["projet_id"])
            i = inserer("tache", dict({k: t[k] for k in ("projet_id", "couloir_id", "titre", "description", "couleur", "categorie_id", "responsable_id", "createur_id", "priorite", "estime", "reference", "repetition")}, debut=dec(t["debut"]), echeance=dec(t["echeance"]),
                                      colonne_id=_structure(p)["colonnes"][0]["id"], position=0, ouverte=1, cree=m, modifie=m, deplace=m))
            executer("INSERT INTO etiquette SELECT ?,nom FROM etiquette WHERE tache_id=?", i, t["id"])
            executer("INSERT INTO sous_tache(tache_id,titre,responsable_id,estime,position) SELECT ?,titre,responsable_id,estime,position FROM sous_tache WHERE tache_id=?", i, t["id"])
            inserer("mouvement", dict(tache_id=i, projet_id=p["id"], colonne_id=_structure(p)["colonnes"][0]["id"], date=m))
            trace(u, p["id"], i, "tâche répétée, créée automatiquement")


@route("POST", r"taches/(\d+)/(\w+)")
def tache_action(h, u, q, x, i, a):
    t = tache(u, i, AGIR)
    tid, pid = t["id"], t["projet_id"]
    with tx():
        if a in ("fermer", "rouvrir"):
            etat(u, t, a == "rouvrir")
        elif a == "commentaire":
            n = int(x.get("id") or 0)
            if n:
                c = un("SELECT * FROM commentaire WHERE id=? AND tache_id=?", n, tid)
                if not c or (c["auteur_id"] != u["id"] and t["_projet"]["niveau"] < GERER):
                    raise Erreur("Vous ne pouvez pas modifier ce commentaire.", 403)
            txt = str(x.get("texte") or "").strip()[:100000]
            if x.get("supprimer") and n:
                executer("DELETE FROM commentaire WHERE id=?", n)
            elif not txt:
                raise Erreur("Écrivez un commentaire.")
            elif n:
                modifier("commentaire", n, dict(texte=txt))
            else:
                inserer("commentaire", dict(tache_id=tid, auteur_id=u["id"], date=maintenant(), texte=txt))
                trace(u, pid, tid, "a commenté la tâche")
                cites = {m.lower() for m in re.findall(r"@([\w.-]+)", txt)}
                vus = set()
                for z in personnes(pid):
                    if z["login"].lower() in cites:
                        vus.add(z["id"])
                        prevenir(u, z["id"], t, "%s vous a cité" % nom_de(u))
                for z in {t["responsable_id"], t["createur_id"]} - vus - {None}:
                    prevenir(u, z, t, "Nouveau commentaire de %s" % nom_de(u))
        elif a == "sous":
            n = int(x.get("id") or 0)
            s = un("SELECT * FROM sous_tache WHERE id=? AND tache_id=?", n, tid) if n else None
            if n and not s:
                raise Erreur("Sous-tâche introuvable.", 404)
            if x.get("supprimer"):
                executer("DELETE FROM sous_tache WHERE id=?", n)
            elif "chrono" in x and s:
                if s["chrono"]:
                    modifier("sous_tache", n, dict(passe=round((s["passe"] or 0) + (time.time() - s["chrono"]) / 3600, 2), chrono=None))
                else:                                      # un seul chronomètre par personne
                    executer("UPDATE sous_tache SET passe=coalesce(passe,0)+round((?-chrono)/3600.0,2), chrono=NULL WHERE chrono_par=? AND chrono IS NOT NULL", time.time(), u["id"])
                    modifier("sous_tache", n, dict(chrono=time.time(), chrono_par=u["id"], etat=max(1, s["etat"]) if s["etat"] != 2 else 1))
            elif s:
                d = {}
                if "etat" in x:
                    d["etat"] = min(max(int(x["etat"]), 0), 2)
                    if d["etat"] == 2 and s["chrono"]:
                        d.update(passe=round((s["passe"] or 0) + (time.time() - s["chrono"]) / 3600, 2), chrono=None)
                if str(x.get("titre") or "").strip():
                    d["titre"] = str(x["titre"]).strip()[:300]
                modifier("sous_tache", n, d)
            else:
                ti = str(x.get("titre") or "").strip()[:300]
                if not ti:
                    raise Erreur("Donnez un titre à la sous-tâche.")
                r = int(x.get("responsable_id") or 0) or None
                if r and r not in [z["id"] for z in personnes(pid)]:
                    raise Erreur("Cette personne ne participe pas au projet.")
                inserer("sous_tache", dict(tache_id=tid, titre=ti, responsable_id=r, estime=float(str(x.get("estime") or 0).replace(",", ".")), position=val("SELECT count(*) FROM sous_tache WHERE tache_id=?", tid)))
            tot = un("SELECT coalesce(sum(passe),0) p, count(*) n FROM sous_tache WHERE tache_id=?", tid)
            if tot["p"]:
                modifier("tache", tid, dict(passe=round(tot["p"], 2)))
        elif a == "lien":
            if x.get("supprimer"):
                executer("DELETE FROM lien WHERE id=? AND (a=? OR b=?)", int(x["supprimer"]), tid, tid)
            else:
                b = tache(u, int(str(x.get("tache") or 0).lstrip("#") or 0))["id"]
                if b == tid or x.get("type") not in LIENS:
                    raise Erreur("Choisissez une autre tâche et le type de lien.")
                executer("INSERT OR IGNORE INTO lien(a,b,type) VALUES(?,?,?)", tid, b, x["type"])
        elif a == "web":
            if x.get("supprimer"):
                executer("DELETE FROM lien_web WHERE id=? AND tache_id=?", int(x["supprimer"]), tid)
            else:
                url = str(x.get("url") or "").strip()[:2000]
                if not re.match(r"https?://[^\s\"<>]+$", url):
                    raise Erreur("L'adresse doit commencer par https:// ou http://")
                inserer("lien_web", dict(tache_id=tid, url=url, titre=str(x.get("titre") or "").strip()[:200] or url))
        elif a == "dupliquer":
            p = projet(u, x.get("projet_id") or pid, AGIR)
            autre = p["id"] != pid
            n = creer_tache(u, p, dict({k: t[k] for k in ("titre", "description", "couleur", "priorite", "debut", "echeance", "estime", "reference")}, etiquettes=[e["nom"] for e in tous("SELECT nom FROM etiquette WHERE tache_id=?", tid)],
                                       **({} if autre else dict(categorie_id=t["categorie_id"], responsable_id=t["responsable_id"], colonne_id=t["colonne_id"], couloir_id=t["couloir_id"]))))
            executer("INSERT INTO sous_tache(tache_id,titre,estime,position) SELECT ?,titre,estime,position FROM sous_tache WHERE tache_id=?", n, tid)
            return dict(id=n)
        else:
            raise Erreur("Action inconnue.", 404)
        modifier("tache", tid, dict(modifie=maintenant()))
    return dict(ok=True)


def _supprimer_tache(tid):
    documents.supprimer_tout("tache", tid)
    for t in ("etiquette", "sous_tache", "commentaire", "lien_web", "mouvement", "activite"):
        executer("DELETE FROM %s WHERE tache_id=?" % t, tid)
    executer("DELETE FROM lien WHERE a=? OR b=?", tid, tid)
    executer("DELETE FROM tache WHERE id=?", tid)


@route("DELETE", r"taches/(\d+)")
def tache_suppr(h, u, q, x, i):
    t = tache(u, i, AGIR)
    if t["_projet"]["niveau"] < GERER and t["createur_id"] != u["id"]:
        raise Erreur("Seul le créateur de la tâche ou un gérant peut la supprimer.", 403)
    with tx():
        _supprimer_tache(t["id"])
        trace(u, t["projet_id"], None, "a supprimé la tâche #%d « %s »" % (t["id"], t["titre"][:100]))
    return dict(ok=True)


S.ACCES_DOC["tache"] = lambda u, i, ecrire: tache(u, i, AGIR if ecrire else LIRE)


# ------------------------------------------------------------------ accueil, activité, analyses
@route("GET", "accueil_kanban")
def accueil(h, u, q, x):
    ids = ",".join(str(p["id"]) for p in mes_projets(u)) or "0"
    return dict(miennes=lister(u, "responsable:moi", tri="coalesce(nullif(t.echeance,''),'9999'), t.priorite DESC", limite=40), projets=projets(h, u, {}, x),
                sous=tous("SELECT s.id,s.titre,s.tache_id,t.titre tache,s.chrono FROM sous_tache s JOIN tache t ON t.id=s.tache_id WHERE s.responsable_id=? AND s.etat<2 AND t.ouverte=1 AND t.projet_id IN (%s) LIMIT 20" % ids, u["id"]),
                activite=[dict(a, auteur=nom_ref("utilisateur", a["auteur_id"])) for a in tous("SELECT a.*,t.titre,p.nom projet FROM activite a LEFT JOIN tache t ON t.id=a.tache_id JOIN projet p ON p.id=a.projet_id WHERE a.projet_id IN (%s) ORDER BY a.id DESC LIMIT 15" % ids)])


@route("GET", r"projets/(\d+)/activite")
def activite(h, u, q, x, i):
    p = projet(u, i)
    return dict(nom=p["nom"], niveau=p["niveau"], lignes=[dict(a, auteur=nom_ref("utilisateur", a["auteur_id"])) for a in tous("SELECT a.*,t.titre FROM activite a LEFT JOIN tache t ON t.id=a.tache_id WHERE a.projet_id=? ORDER BY a.id DESC LIMIT 200", p["id"])])


@route("GET", r"projets/(\d+)/analyses")
def analyses(h, u, q, x, i):
    p = projet(u, i)
    pid, st = p["id"], _structure(p)
    jours = min(max(int(q.get("jours") or 30), 7), 365)
    fin = dt.date.today()
    deb = fin - dt.timedelta(jours - 1)
    ts = tous("SELECT id,cree,clos,ouverte,responsable_id,estime,passe,colonne_id FROM tache WHERE projet_id=?", pid)
    mv = {}
    for m in tous("SELECT tache_id,colonne_id,date FROM mouvement WHERE projet_id=? ORDER BY id", pid):
        mv.setdefault(m["tache_id"], []).append((m["date"], m["colonne_id"]))
    flux, pas = [], max(1, jours // 60)
    d = deb
    while d <= fin:
        lim = d.isoformat() + " 23:59:59"
        n, f = {c["id"]: 0 for c in st["colonnes"]}, 0
        for t in ts:
            if (t["cree"] or "") > lim:
                continue
            if t["clos"] and t["clos"] <= lim:
                f += 1
                continue
            col = next((c for q_, c in reversed(mv.get(t["id"], [])) if q_ <= lim), None)
            if col in n:
                n[col] += 1
        flux.append(dict(k=d.isoformat(), colonnes=[n[c["id"]] for c in st["colonnes"]], fermees=f))
        d += dt.timedelta(pas)
    fermees = [t for t in ts if t["clos"] and t["clos"][:10] >= deb.isoformat()]
    premiere = st["colonnes"][0]["id"]
    total, cycle = [], []
    for t in fermees:
        z = lire_date(t["clos"])
        total.append((z - lire_date(t["cree"])).total_seconds() / 86400)
        a = next((q_ for q_, c in mv.get(t["id"], []) if c != premiere), None)
        if a:
            cycle.append((z - lire_date(a)).total_seconds() / 86400)
    moy = lambda l: round(sum(l) / len(l), 1) if l else None
    gens = {}
    for t in ts:
        g = gens.setdefault(t["responsable_id"], dict(nom=nom_ref("utilisateur", t["responsable_id"]) or "Personne", ouvertes=0, fermees=0, estime=0, passe=0))
        g["ouvertes" if t["ouverte"] else "fermees"] += 1
        g["estime"] = round(g["estime"] + (t["estime"] or 0), 1)
        g["passe"] = round(g["passe"] + (t["passe"] or 0), 1)
    sem = {}
    for t in ts:
        for k, n in (("cree", 0), ("clos", 1)):
            if t[k] and t[k][:10] >= deb.isoformat():
                z = lire_date(t[k]).date()
                z = z if jours <= 31 else z - dt.timedelta(z.weekday())
                sem.setdefault(z.isoformat(), [0, 0])[n] += 1
    d, serie = deb if jours <= 31 else deb - dt.timedelta(deb.weekday()), []
    while d <= fin:
        serie.append(dict(k=d.strftime("%d/%m"), v=sem.get(d.isoformat(), [0, 0])))
        d += dt.timedelta(1 if jours <= 31 else 7)
    return dict(nom=p["nom"], niveau=p["niveau"], jours=jours, colonnes=[dict(nom=c["nom"], n=sum(1 for t in ts if t["ouverte"] and t["colonne_id"] == c["id"])) for c in st["colonnes"]], flux=flux, serie=serie, ouvertes=sum(t["ouverte"] for t in ts), fermees=len(fermees),
                delai=moy(total), cycle=moy(cycle), gens=sorted(gens.values(), key=lambda g: -g["ouvertes"]), estime=round(sum(t["estime"] or 0 for t in ts), 1), passe=round(sum(t["passe"] or 0 for t in ts), 1))


@route("GET", r"public/([\w-]{20,})", public=True)
def public(h, u, q, x, jeton):
    p = un("SELECT id,nom,description FROM projet WHERE jeton=? AND archive=0", jeton)
    if not p:
        raise Erreur("Ce lien n'est plus valable.", 404)
    st = _structure(p)
    r = tous("SELECT id,titre,couleur,colonne_id,couloir_id,echeance,priorite FROM tache WHERE projet_id=? AND ouverte=1 ORDER BY position", p["id"])
    return dict(nom=p["nom"], description=p["description"], colonnes=[dict(id=c["id"], nom=c["nom"]) for c in st["colonnes"]], couloirs=[dict(id=c["id"], nom=c["nom"]) for c in st["couloirs"]], taches=r)


def rappels():
    """Prévient le responsable avant l'échéance (une fois par tâche)."""
    lim = (dt.date.today() + dt.timedelta(param("rappel_jours"))).isoformat()
    n = 0
    for t in tous("SELECT t.* FROM tache t JOIN projet p ON p.id=t.projet_id WHERE p.archive=0 AND t.ouverte=1 AND t.responsable_id IS NOT NULL AND t.echeance<>'' AND substr(t.echeance,1,10)<=? AND t.rappel IS NULL", lim):
        with tx():
            modifier("tache", t["id"], dict(rappel=maintenant()))
            j = lire_date(t["echeance"]).strftime("%d/%m/%Y")
            notifier(t["responsable_id"], "Échéance le %s · #%d %s" % (j, t["id"], t["titre"][:100]), "tache/%d" % t["id"], "[MCIE Kanban #%d] Échéance le %s" % (t["id"], j), "La tâche « %s » est à terminer pour le %s." % (t["titre"], j))
        n += 1
    return "%d rappel(s)" % n


S.TACHES.append(("Rappels d'échéance", 900, rappels))
S.RECHERCHES.append(lambda u, t: [dict(url="projet/%d" % p["id"], nom=p["nom"], type="Projet", plus="") for p in mes_projets(u) if sans_accent(t) in sans_accent(p["nom"])] +
                    [dict(url="tache/%d" % r["id"], nom="#%d %s" % (r["id"], r["titre"]), type="Tâche", plus=r["projet"]) for r in lister(u, t, defaut="toutes", limite=60)])
S.MOI.append(lambda u: dict(couleurs=COULEURS, prios=PRIO, types_liens={k: v[0] for k, v in LIENS.items()}, cree_projet=u["profil"] != "utilisateur" or bool(param("tous_creent")),
                            groupes=groupes_de(u["id"])))
