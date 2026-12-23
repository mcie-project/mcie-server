# -*- coding: utf-8 -*-
"""MCIE ITSM : tickets, problèmes et changements (cycle de vie, acteurs, délais, règles, validations)."""
import datetime as dt
import re

from . import courriel, documents, objets
from . import schema as S
from .core import (Calendrier, Erreur, ecrire_date, executer, inserer, journal, lire_date, maintenant, modifier, nom_de, param, sans_accent, tous,
                   tx, un, val)

MATRICE = [[1, 1, 2, 2, 2], [1, 2, 2, 3, 3], [2, 2, 3, 4, 4], [2, 3, 4, 4, 5], [2, 3, 4, 5, 5]]   # [urgence-1][impact-1]
EDITABLES = ("titre", "contenu", "type", "urgence", "impact", "priorite", "categorie_id", "lieu_id", "source", "causes", "symptomes", "impacts",
             "deploiement", "retour_arriere", "controle", "prevu_debut", "prevu_fin", "statut", "ouvert")
LIBS = {"titre": "Titre", "contenu": "Description", "type": "Type", "urgence": "Urgence", "impact": "Impact", "priorite": "Priorité", "categorie_id": "Catégorie",
        "lieu_id": "Lieu", "source": "Origine", "causes": "Causes", "symptomes": "Symptômes", "impacts": "Conséquences", "deploiement": "Plan de déploiement",
        "retour_arriere": "Plan de retour arrière", "controle": "Contrôles", "prevu_debut": "Début prévu", "prevu_fin": "Fin prévue", "statut": "Statut", "ouvert": "Ouverture"}
ROLES = ("demandeur", "observateur", "attribue")


def staff(u):
    return u["profil"] in S.STAFF


def agit(u):
    return u["profil"] in S.AGIT


def lib_statut(genre, s):
    return dict(S.ITIL[genre]["statuts"]).get(s, s)


def implique(u, i, roles=ROLES):
    """L'utilisateur est-il acteur du ticket, directement ou par un de ses groupes ?"""
    return bool(val("""SELECT 1 FROM itil_acteur WHERE itil_id=? AND role IN (%s) AND (utilisateur_id=? OR groupe_id IN
                       (SELECT groupe_id FROM membre WHERE utilisateur_id=?))""" % ",".join("?" * len(roles)), i, *roles, u["id"], u["id"]))


def _validateur(u, i):
    return bool(val("SELECT 1 FROM itil_evt WHERE itil_id=? AND nature='validation' AND cible_id=?", i, u["id"]))


def charger(u, i, genre=None):
    t = un("SELECT * FROM itil WHERE id=?", i)
    if not t or (genre and t["genre"] != genre):
        raise Erreur("Ticket n° %s introuvable." % i, 404)
    if not staff(u):
        if t["supprime"] or t["genre"] != "ticket" and not _validateur(u, i) or not (implique(u, i) or t["cree_par"] == u["id"] or _validateur(u, i)):
            raise Erreur("Ticket n° %s introuvable." % i, 404)     # ne pas révéler l'existence du ticket
    return t


def acteurs(i):
    r = tous("SELECT * FROM itil_acteur WHERE itil_id=? ORDER BY id", i)
    for a in r:
        a["nom"] = objets.nom_ref("utilisateur", a["utilisateur_id"]) if a["utilisateur_id"] else objets.nom_ref("groupe", a["groupe_id"])
    return r


# ------------------------------------------------------------------ délais (SLA)
def _delais(t):
    s = un("SELECT * FROM sla WHERE actif=1 AND priorite=?", str(t["priorite"]))
    if not s or t["genre"] != "ticket":
        return dict(sla_id=None, tto=None, ttr=None)
    cal, dep = Calendrier(), lire_date(t["ouvert"])
    return dict(sla_id=s["id"], tto=ecrire_date(cal.ajouter(dep, s["tto"])) if s["tto"] else None,
                ttr=ecrire_date(cal.ajouter(dep, s["ttr"])) if s["ttr"] else None)


def _recaler(t, d):
    """Fin d'attente : les échéances sont repoussées du temps ouvré passé en attente."""
    if t.get("attente_depuis"):
        cal = Calendrier()
        perdu = cal.entre(lire_date(t["attente_depuis"]), dt.datetime.now())
        for k in ("tto", "ttr"):
            if d.get(k, t[k]) and not (k == "tto" and t["pris"]):
                d[k] = ecrire_date(cal.ajouter(lire_date(d.get(k, t[k])), perdu))
        d["attente_depuis"] = None


def _nouveaux_delais(t, d):
    """Changement de priorité : nouveaux délais, en conservant le temps déjà passé en attente."""
    n = dict(t, **d)
    nd = _delais(n)
    if t["sla_id"] and t["ttr"] and nd["ttr"]:
        cal = Calendrier()
        s = un("SELECT * FROM sla WHERE id=?", t["sla_id"])
        if s and s["ttr"]:
            sans_attente = cal.ajouter(lire_date(t["ouvert"]), s["ttr"])
            decalage = cal.entre(sans_attente, lire_date(t["ttr"])) if lire_date(t["ttr"]) > sans_attente else 0
            for k in ("tto", "ttr"):
                if nd[k] and decalage:
                    nd[k] = ecrire_date(cal.ajouter(lire_date(nd[k]), decalage))
    d.update(nd)


def _changer_statut(t, s, d):
    """Effets d'un changement de statut sur les dates."""
    m = maintenant()
    if s == t["statut"]:
        return
    d["statut"] = s
    if t["statut"] == "attente":
        _recaler(t, d)
    if s == "attente":
        d["attente_depuis"] = m
    if s in ("attribue", "planifie", "attente", "resolu", "clos") and not t["pris"] and t["genre"] == "ticket":
        d["pris"] = m
    if s == "resolu":
        d["resolu"], d["clos"] = m, None
    elif s in ("clos", "refuse"):
        d["resolu"], d["clos"] = t["resolu"] or m, m
    elif t["statut"] in S.TERMINES:
        d["resolu"] = d["clos"] = None


# ------------------------------------------------------------------ règles métier
def _appliquer_regles(t, demandeur, courriel_dem, noter=None):
    """Complète le nouveau ticket : catégorie, urgence, impact, attributions."""
    grp, tec = set(), set()
    for r in tous("SELECT * FROM regle WHERE actif=1 ORDER BY ordre, id"):
        ch = r["champ"]
        v = {"titre": t["titre"], "contenu": t["contenu"], "source": t["source"], "type": t["type"],
             "demandeur": "%s %s" % ((demandeur or {}).get("login", ""), (demandeur or {}).get("mail") or courriel_dem or ""),
             "categorie": objets.nom_ref("categorie", t["categorie_id"])}.get(ch) or ""
        a, b = sans_accent(v), sans_accent(r["valeur"])
        if ch == "demandeur" and r["test"] in ("egal", "commence"):
            ok = any(x == b if r["test"] == "egal" else x.startswith(b) for x in a.split())
        elif r["test"] == "regex":
            try:
                ok = bool(re.search(r["valeur"], v[:5000], re.I))
            except re.error:
                ok = False
        else:
            ok = {"contient": b in a, "egal": a == b, "commence": a.startswith(b)}.get(r["test"], False)
        if ok:
            for k in ("categorie_id", "urgence", "impact"):
                if r[k]:
                    t[k] = int(r[k])
            if r["groupe_id"]:
                grp.add(r["groupe_id"])
            if r["technicien_id"]:
                tec.add(r["technicien_id"])
    c = un("SELECT * FROM categorie WHERE id=?", t["categorie_id"]) if t["categorie_id"] else None
    vus = set()
    while c and not grp and not tec and c["id"] not in vus:      # attribution d'office de la catégorie, ou de sa parente
        vus.add(c["id"])
        if c["groupe_id"]:
            grp.add(c["groupe_id"])
        if c["technicien_id"]:
            tec.add(c["technicien_id"])
        c = un("SELECT * FROM categorie WHERE id=?", c["parent_id"]) if c["parent_id"] else None
    return grp, tec


# ------------------------------------------------------------------ création
def _niveau(v, defaut, haut=5):
    try:
        return min(max(int(v or defaut), 1), haut)
    except (TypeError, ValueError):
        raise Erreur("Niveau invalide.")


def _ref(cle, v):
    return objets._convertir(dict(type="ref", vers=cle, lib=S.OBJETS[cle]["lib"], nom="x"), v)


def creer(u, genre, x, source=None):
    if genre not in S.ITIL:
        raise Erreur("Genre inconnu.", 404)
    if u["profil"] == "observateur" or (genre != "ticket" and not agit(u)):
        raise Erreur("Accès refusé avec votre profil.", 403)
    titre = re.sub(r"\s+", " ", str(x.get("titre") or "")).strip()[:250]
    if not titre:
        raise Erreur("Le titre est obligatoire.")
    m = maintenant()
    t = dict(genre=genre, titre=titre, contenu=str(x.get("contenu") or "").strip()[:200000], statut="nouveau", ouvert=m, modifie=m, cree_par=u["id"],
             type=x.get("type") if x.get("type") in ("incident", "demande") else "incident", source=source or (x.get("source") if agit(u) and x.get("source") in S.SOURCES else "portail"),
             urgence=_niveau(x.get("urgence"), 3), impact=_niveau(x.get("impact"), param("ticket_impact_defaut")) if agit(u) else param("ticket_impact_defaut"),
             categorie_id=_ref("categorie", x.get("categorie_id")), lieu_id=_ref("lieu", x.get("lieu_id")), catalogue_id=x.get("_catalogue_id"))
    for k in ("causes", "symptomes", "impacts", "deploiement", "retour_arriere", "controle"):
        if x.get(k) and genre != "ticket":
            t[k] = str(x[k])[:200000]
    for k in ("prevu_debut", "prevu_fin"):
        if x.get(k) and genre != "ticket":
            t[k] = ecrire_date(lire_date(x[k]))
    act = {r: {"u": set(), "g": set()} for r in ROLES}
    if agit(u):
        for r in ROLES:
            for a in x.get(r + "s") or []:
                g = isinstance(a, dict) and a.get("groupe_id")
                if g:
                    act[r]["g"].add(_ref("groupe", g))
                else:
                    act[r]["u"].add(_ref("utilisateur", a["utilisateur_id"] if isinstance(a, dict) else a))
        if x.get("ouvert"):
            t["ouvert"] = min(ecrire_date(lire_date(x["ouvert"])), m)
    if not agit(u) or (genre == "ticket" and not act["demandeur"]["u"] and not act["demandeur"]["g"]):
        act["demandeur"]["u"].add(u["id"])
    with tx():
        dem = un("SELECT * FROM utilisateur WHERE id=?", next(iter(act["demandeur"]["u"]), 0))
        if genre == "ticket":
            g, te = _appliquer_regles(t, dem, None)
            if not act["attribue"]["u"] and not act["attribue"]["g"]:
                act["attribue"]["g"] |= g
                act["attribue"]["u"] |= te
        t["priorite"] = _niveau(x.get("priorite"), 3, 6) if agit(u) and x.get("priorite") else MATRICE[t["urgence"] - 1][t["impact"] - 1]
        t.update(_delais(t))
        if act["attribue"]["u"] and genre == "ticket":
            t["statut"], t["pris"] = "attribue", m
        i = inserer("itil", t)
        for r in ROLES:
            for a in act[r]["u"]:
                inserer("itil_acteur", dict(itil_id=i, role=r, utilisateur_id=a))
            for a in act[r]["g"]:
                inserer("itil_acteur", dict(itil_id=i, role=r, groupe_id=a))
        for a in x.get("actifs") or []:
            a = _ref("actif", a)
            if agit(u) or val("SELECT utilisateur_id FROM actif WHERE id=?", a) == u["id"]:
                executer("INSERT OR IGNORE INTO itil_actif VALUES(?,?)", i, a)
        if x.get("lie_a") and agit(u):
            lier(u, i, int(x["lie_a"]))
        journal(u, "création", genre, i, titre)
        notifier(i, "creation", u)
    return i


def commander(u, cid, reponses):
    """Demande faite depuis le catalogue de services."""
    c = un("SELECT * FROM catalogue WHERE id=? AND actif=1", cid)
    if not c:
        raise Erreur("Ce service n'est plus proposé.", 404)
    lignes = []
    for n, q in enumerate(objets.lire_questions(c["questions"])):
        v = reponses.get(str(n))
        v = ("Oui" if v in (True, 1, "1", "on") else "Non") if q["type"] == "case" else str(v or "").strip()
        if q["requis"] and (not v or (q["type"] == "case" and v == "Non")):
            raise Erreur("« %s » est obligatoire." % q["lib"])
        if v and q["type"] == "liste" and v not in q["choix"]:
            raise Erreur("« %s » : choix non prévu." % q["lib"])
        if v and q["type"] == "date":
            v = lire_date(v).strftime("%d/%m/%Y")
        if v:
            lignes.append("**%s**\n%s" % (q["lib"], v))
    with tx():
        i = creer(u, "ticket", dict(titre=c["nom"], contenu="\n\n".join(lignes), type=c["type"], categorie_id=c["categorie_id"], _catalogue_id=c["id"],
                                    urgence=reponses.get("urgence") or 3, actifs=reponses.get("actifs")), source="catalogue")
        if c["validation"]:
            for s in tous("SELECT id FROM utilisateur WHERE profil='superviseur' AND actif=1") or tous("SELECT id FROM utilisateur WHERE profil='admin' AND actif=1"):
                _demander_validation(None, i, s["id"], "Accord demandé automatiquement pour « %s »." % c["nom"])
    return i


# ------------------------------------------------------------------ modification
def maj(u, i, x):
    t = charger(u, i)
    if not agit(u):
        raise Erreur("Accès refusé avec votre profil.", 403)
    if t["statut"] == "clos" and x.get("statut") in (None, "clos"):
        raise Erreur("Ticket clos : rouvrez-le avant de le modifier.")
    d = {}
    for k in EDITABLES:
        if k not in x or k == "statut":
            continue
        v = x[k]
        if k in ("urgence", "impact"):
            v = _niveau(v, 3)
        elif k == "priorite":
            v = _niveau(v, 3, 6)
        elif k in ("categorie_id", "lieu_id"):
            v = _ref(k[:-3], v)
        elif k in ("prevu_debut", "prevu_fin", "ouvert"):
            v = ecrire_date(lire_date(v)) if v else None
            if k == "ouvert" and (not v or v > maintenant()):
                raise Erreur("Date d'ouverture invalide.")
        elif k == "type" and v not in ("incident", "demande"):
            raise Erreur("Type invalide.")
        elif k == "source" and v not in S.SOURCES:
            raise Erreur("Origine invalide.")
        else:
            v = str(v or "").strip()[:200000]
            if k == "titre" and not v:
                raise Erreur("Le titre est obligatoire.")
        if (t[k] or None) != (v or None):
            d[k] = v
    if ("urgence" in d or "impact" in d) and "priorite" not in d:
        p = MATRICE[d.get("urgence", t["urgence"]) - 1][d.get("impact", t["impact"]) - 1]
        if p != t["priorite"]:
            d["priorite"] = p
    s = x.get("statut")
    if s and s != t["statut"]:
        if s not in dict(S.ITIL[t["genre"]]["statuts"]):
            raise Erreur("Statut invalide.")
        if t["genre"] == "changement" and s in ("attribue", "planifie", "test", "resolu") and val(
                "SELECT 1 FROM itil_evt WHERE itil_id=? AND nature='validation' AND etat='attente'", i):
            raise Erreur("Une validation est encore en attente pour ce changement.")
        _changer_statut(t, s, d)
    if not d:
        return
    if "priorite" in d or "ouvert" in d:
        att = {k: d[k] for k in ("tto", "ttr") if k in d}
        if not att:
            _nouveaux_delais(t, d)
    d["modifie"] = maintenant()
    d["alerte"] = 0
    with tx():
        modifier("itil", i, d)
        det = []
        for k, v in d.items():
            if k in LIBS:
                a, b = t[k], v
                if k in ("categorie_id", "lieu_id"):
                    a, b = objets.nom_ref(k[:-3], a), objets.nom_ref(k[:-3], b)
                elif k == "statut":
                    a, b = lib_statut(t["genre"], a), lib_statut(t["genre"], b)
                elif k in ("urgence", "impact", "priorite"):
                    a, b = S.PRIORITES.get(a), S.PRIORITES.get(b)
                det.append("%s modifiée" % LIBS[k] if k in ("contenu",) else "%s : %s → %s" % (LIBS[k], str(a or "∅")[:100], str(b or "∅")[:100]))
        if det:
            journal(u, "modification", t["genre"], i, "\n".join(det))
        if "statut" in d:
            notifier(i, "statut", u)


def acteur(u, i, role, uid=None, gid=None, retirer=False):
    t = charger(u, i)
    if role not in ROLES:
        raise Erreur("Rôle inconnu.")
    if not agit(u) and not (role == "observateur" and implique(u, i, ("demandeur",))):
        raise Erreur("Accès refusé avec votre profil.", 403)
    if t["statut"] == "clos":
        raise Erreur("Ticket clos.")
    uid, gid = _ref("utilisateur", uid), _ref("groupe", gid)
    if not (uid or gid):
        raise Erreur("Choisissez un utilisateur ou un groupe.")
    if role == "attribue" and uid and not retirer and val("SELECT profil FROM utilisateur WHERE id=?", uid) not in S.AGIT:
        raise Erreur("Seul un technicien, un superviseur ou un administrateur peut recevoir un ticket.")
    nom = objets.nom_ref("utilisateur", uid) if uid else objets.nom_ref("groupe", gid)
    lib = {"demandeur": "Demandeur", "observateur": "Observateur", "attribue": "Attribué à"}[role]
    with tx():
        if retirer:
            executer("DELETE FROM itil_acteur WHERE itil_id=? AND role=? AND utilisateur_id IS ? AND groupe_id IS ?", i, role, uid, gid)
            journal(u, "acteur retiré", t["genre"], i, "%s : %s" % (lib, nom))
        else:
            if val("SELECT 1 FROM itil_acteur WHERE itil_id=? AND role=? AND utilisateur_id IS ? AND groupe_id IS ?", i, role, uid, gid):
                return
            inserer("itil_acteur", dict(itil_id=i, role=role, utilisateur_id=uid, groupe_id=gid))
            journal(u, "acteur ajouté", t["genre"], i, "%s : %s" % (lib, nom))
            if role == "attribue":
                d = {}
                if t["statut"] == "nouveau" and t["genre"] != "changement":
                    _changer_statut(t, "attribue", d)
                d["modifie"] = maintenant()
                modifier("itil", i, d)
                notifier(i, "attribution", u, seulement=(uid, gid))


# ------------------------------------------------------------------ fil du ticket
def evenement(u, i, x):
    """Ajoute un suivi, une tâche ou une solution."""
    t = charger(u, i)
    nature = x.get("nature")
    texte = str(x.get("contenu") or "").strip()[:200000]
    if nature not in ("suivi", "tache", "solution"):
        raise Erreur("Élément inconnu.")
    if not texte:
        raise Erreur("Écrivez un texte.")
    if nature != "suivi" and not agit(u):
        raise Erreur("Accès refusé avec votre profil.", 403)
    if u["profil"] == "observateur" and not implique(u, i):
        raise Erreur("Accès refusé avec votre profil.", 403)
    if t["statut"] == "clos":
        raise Erreur("Ticket clos : rouvrez-le pour ajouter un élément.")
    m = maintenant()
    e = dict(itil_id=i, nature=nature, auteur_id=u["id"], date=m, contenu=texte, prive=1 if x.get("prive") and staff(u) and nature != "solution" else 0)
    d = {"modifie": m}
    if nature == "tache":
        try:
            e["duree"] = max(0, min(int(x.get("duree") or 0), 100000))
        except ValueError:
            raise Erreur("Durée invalide.")
        e["etat"] = "fait" if x.get("etat") == "fait" else "a_faire"
        e["cible_id"] = _ref("utilisateur", x.get("cible_id")) or u["id"]
        if x.get("debut"):
            a = lire_date(x["debut"])
            b = lire_date(x["fin"]) if x.get("fin") else a + dt.timedelta(minutes=e["duree"] or 60)
            if b <= a:
                raise Erreur("La fin de la tâche doit être après le début.")
            e["debut"], e["fin"] = ecrire_date(a), ecrire_date(b)
            if e["etat"] == "a_faire" and t["statut"] in ("nouveau", "attribue"):
                _changer_statut(t, "planifie", d)
    elif nature == "solution":
        if t["statut"] in S.TERMINES:
            raise Erreur("Ce ticket est déjà résolu.")
        e["etat"] = "proposee"
        _changer_statut(t, "resolu", d)
    else:
        demande = implique(u, i, ("demandeur",)) and not implique(u, i, ("attribue",))
        if demande and t["statut"] == "attente":
            _changer_statut(t, "attribue", d)          # le demandeur a répondu : le ticket repart
        elif demande and not agit(u) and t["statut"] == "resolu":
            raise Erreur("Le ticket est résolu : acceptez la solution, ou refusez-la en expliquant pourquoi.")
        elif agit(u) and not demande and x.get("attente") and t["statut"] not in S.TERMINES:
            _changer_statut(t, "attente", d)
        elif agit(u) and not demande and not t["pris"] and t["genre"] == "ticket":
            d["pris"] = m
    with tx():
        n = inserer("itil_evt", e)
        modifier("itil", i, d)
        if not e["prive"]:
            notifier(i, nature, u, texte)
        elif nature == "suivi":
            notifier(i, nature, u, texte, interne=True)
    return n


def modifier_evenement(u, n, x):
    e = un("SELECT * FROM itil_evt WHERE id=?", n)
    if not e:
        raise Erreur("Élément introuvable.", 404)
    t = charger(u, e["itil_id"])
    if e["nature"] not in ("suivi", "tache") or not agit(u) or (e["auteur_id"] != u["id"] and e["cible_id"] != u["id"] and u["profil"] not in S.CHEFS):
        raise Erreur("Vous ne pouvez pas modifier cet élément.", 403)
    if t["statut"] == "clos":
        raise Erreur("Ticket clos.")
    with tx():
        if x.get("supprimer"):
            executer("DELETE FROM itil_evt WHERE id=?", n)
            journal(u, "élément supprimé", t["genre"], t["id"], "%s : %s" % (e["nature"], (e["contenu"] or "")[:200]))
            return
        d = {}
        if "contenu" in x and str(x["contenu"]).strip():
            d["contenu"] = str(x["contenu"]).strip()[:200000]
        if e["nature"] == "tache":
            if x.get("etat") in ("a_faire", "fait"):
                d["etat"] = x["etat"]
            if "duree" in x:
                d["duree"] = max(0, int(x["duree"] or 0))
        modifier("itil_evt", n, d)
        modifier("itil", t["id"], {"modifie": maintenant()})


def repondre_solution(u, i, accepte, texte=""):
    t = charger(u, i)
    if t["statut"] != "resolu":
        raise Erreur("Aucune solution à valider.")
    if not (implique(u, i, ("demandeur",)) or agit(u)):
        raise Erreur("Accès refusé.", 403)
    e = un("SELECT * FROM itil_evt WHERE itil_id=? AND nature='solution' ORDER BY id DESC LIMIT 1", i)
    if not accepte and not str(texte).strip():
        raise Erreur("Expliquez en quelques mots pourquoi la solution ne convient pas.")
    d = {"modifie": maintenant(), "alerte": 0}
    with tx():
        if e:
            modifier("itil_evt", e["id"], dict(etat="acceptee" if accepte else "refusee", reponse=str(texte).strip()[:5000]))
        if accepte:
            _changer_statut(t, "clos", d)
        else:
            _changer_statut(t, "attribue", d)
            inserer("itil_evt", dict(itil_id=i, nature="suivi", auteur_id=u["id"], date=maintenant(), contenu="Solution refusée : " + str(texte).strip()[:5000]))
        modifier("itil", i, d)
        journal(u, "solution acceptée" if accepte else "solution refusée", t["genre"], i, str(texte)[:500])
        notifier(i, "accepte" if accepte else "refuse", u, texte)


def rouvrir(u, i, texte):
    t = charger(u, i)
    if t["statut"] not in S.TERMINES:
        raise Erreur("Ce ticket n'est pas clos.")
    if not agit(u) and not (param("reouverture") and implique(u, i, ("demandeur",))):
        raise Erreur("Accès refusé.", 403)
    if not str(texte or "").strip():
        raise Erreur("Indiquez le motif de la réouverture.")
    d = {"modifie": maintenant(), "note": None, "alerte": 0}
    _changer_statut(t, "attribue", d)
    with tx():
        modifier("itil", i, d)
        inserer("itil_evt", dict(itil_id=i, nature="suivi", auteur_id=u["id"], date=maintenant(), contenu="Réouverture : " + str(texte).strip()[:5000]))
        journal(u, "réouverture", t["genre"], i, str(texte)[:500])
        notifier(i, "refuse", u, texte)


def noter(u, i, note, texte=""):
    t = charger(u, i)
    if not param("satisfaction") or t["statut"] != "clos" or not implique(u, i, ("demandeur",)):
        raise Erreur("L'enquête de satisfaction n'est pas ouverte pour ce ticket.")
    modifier("itil", i, dict(note=_niveau(note, 0), note_texte=str(texte or "").strip()[:2000]))
    journal(u, "satisfaction", t["genre"], i, "%s / 5" % note)


def _demander_validation(u, i, cible, texte):
    inserer("itil_evt", dict(itil_id=i, nature="validation", auteur_id=u["id"] if u else None, date=maintenant(), contenu=texte, etat="attente", cible_id=cible))
    notifier(i, "validation", u, texte, seulement=(cible, None))


def demander_validation(u, i, cible, texte):
    t = charger(u, i)
    if not agit(u):
        raise Erreur("Accès refusé.", 403)
    if t["statut"] in S.TERMINES:
        raise Erreur("Ticket terminé.")
    cible = _ref("utilisateur", cible)
    if not cible:
        raise Erreur("Choisissez la personne qui doit donner son accord.")
    with tx():
        _demander_validation(u, i, cible, str(texte or "").strip()[:5000] or "Merci de donner votre accord.")
        if t["genre"] == "changement" and t["statut"] in ("nouveau", "evaluation"):
            modifier("itil", i, {"statut": "approbation", "modifie": maintenant()})
        journal(u, "validation demandée", t["genre"], i, objets.nom_ref("utilisateur", cible))


def valider(u, n, accord, texte=""):
    e = un("SELECT * FROM itil_evt WHERE id=? AND nature='validation'", n)
    if not e or (e["cible_id"] != u["id"]):
        raise Erreur("Cette validation ne vous est pas adressée.", 403)
    if e["etat"] != "attente":
        raise Erreur("Vous avez déjà répondu.")
    if not accord and not str(texte or "").strip():
        raise Erreur("Indiquez le motif du refus.")
    t = un("SELECT * FROM itil WHERE id=?", e["itil_id"])
    with tx():
        modifier("itil_evt", n, dict(etat="accordee" if accord else "refusee", reponse=str(texte or "").strip()[:5000], fin=maintenant()))
        if t["genre"] == "changement" and t["statut"] == "approbation":
            r = [y["etat"] for y in tous("SELECT etat FROM itil_evt WHERE itil_id=? AND nature='validation'", t["id"])]
            s = "refuse" if "refusee" in r else None if "attente" in r else "attribue"
            if s:
                d = {"modifie": maintenant()}
                _changer_statut(t, s, d)
                modifier("itil", t["id"], d)
        journal(u, "validation accordée" if accord else "validation refusée", t["genre"], t["id"], str(texte or "")[:500])
        notifier(t["id"], "valide" if accord else "non_valide", u, texte)


def lier(u, a, b, retirer=False):
    if not agit(u):
        raise Erreur("Accès refusé.", 403)
    charger(u, a), charger(u, b)
    if a == b:
        raise Erreur("Un ticket ne peut pas être lié à lui-même.")
    a, b = min(a, b), max(a, b)
    executer("DELETE FROM itil_lien WHERE a=? AND b=?" if retirer else "INSERT OR IGNORE INTO itil_lien VALUES(?,?)", a, b)


def lier_actif(u, i, a, retirer=False):
    charger(u, i)
    a = _ref("actif", a)
    if not a or not (agit(u) or (val("SELECT utilisateur_id FROM actif WHERE id=?", a) == u["id"] and implique(u, i, ("demandeur",)))):
        raise Erreur("Accès refusé.", 403)
    executer("DELETE FROM itil_actif WHERE itil_id=? AND actif_id=?" if retirer else "INSERT OR IGNORE INTO itil_actif VALUES(?,?)", i, a)


def corbeille(u, i, restaurer=False, definitif=False):
    t = charger(u, i)
    if u["profil"] not in S.CHEFS:
        raise Erreur("La suppression est réservée aux superviseurs.", 403)
    with tx():
        if definitif and t["supprime"]:
            documents.supprimer_tout("itil", i)
            for s in ("itil_evt", "itil_acteur", "itil_actif"):
                executer("DELETE FROM %s WHERE itil_id=?" % s, i)
            executer("DELETE FROM itil_lien WHERE a=? OR b=?", i, i)
            executer("DELETE FROM courriel WHERE itil_id=?", i)
            executer("DELETE FROM notif WHERE itil_id=?", i)
            executer("DELETE FROM itil WHERE id=?", i)
            journal(u, "suppression définitive", t["genre"], i, t["titre"])
        else:
            modifier("itil", i, {"supprime": 0 if restaurer else 1, "modifie": maintenant()})
            journal(u, "sortie de la corbeille" if restaurer else "mise à la corbeille", t["genre"], i, t["titre"])


# ------------------------------------------------------------------ lecture
def retard(t, m=None):
    m = m or maintenant()
    if t["statut"] in S.TERMINES:
        return bool(t["ttr"] and t["resolu"] and t["resolu"] > t["ttr"])
    if t["statut"] == "attente":
        return False
    return bool((t["ttr"] and m > t["ttr"]) or (t["tto"] and not t["pris"] and m > t["tto"]))


def lister(u, genre, q):
    if genre not in S.ITIL:
        raise Erreur("Genre inconnu.", 404)
    if genre != "ticket" and not staff(u):
        raise Erreur("Accès refusé.", 403)
    ou, a = "t.genre=? AND t.supprime=?", [genre, 1 if q.get("corbeille") == "1" and staff(u) else 0]
    moi = "SELECT itil_id FROM itil_acteur WHERE role%s AND (utilisateur_id=? OR groupe_id IN (SELECT groupe_id FROM membre WHERE utilisateur_id=?))"
    if not staff(u):
        ou += " AND (t.cree_par=? OR t.id IN (%s) OR t.id IN (SELECT itil_id FROM itil_evt WHERE nature='validation' AND cible_id=?))" % (moi % "<>''")
        a += [u["id"]] * 4
    v = q.get("vue") or ""
    fin = "('resolu','clos','refuse')"
    m = maintenant()
    if v == "ouverts":
        ou += " AND t.statut NOT IN " + fin
    elif v == "miens":
        ou += " AND t.statut NOT IN %s AND t.id IN (%s)" % (fin, moi % "='attribue'")
        a += [u["id"], u["id"]]
    elif v == "demandes":
        ou += " AND t.id IN (%s)" % (moi % "='demandeur'")
        a += [u["id"], u["id"]]
    elif v == "non_attribues":
        ou += " AND t.statut NOT IN %s AND t.id NOT IN (SELECT itil_id FROM itil_acteur WHERE role='attribue')" % fin
    elif v == "retard":
        ou += " AND t.statut NOT IN %s AND t.statut<>'attente' AND ((t.ttr<>'' AND t.ttr<?) OR (t.tto<>'' AND t.pris IS NULL AND t.tto<?))" % fin
        a += [m, m]
    elif v == "valider":
        ou += " AND t.id IN (SELECT itil_id FROM itil_evt WHERE nature='validation' AND etat='attente' AND cible_id=?)"
        a.append(u["id"])
    elif v == "termines":
        ou += " AND t.statut IN " + fin
    for k in ("statut", "type", "priorite", "urgence", "source", "categorie_id", "lieu_id"):
        if q.get("f_" + k):
            ou += " AND t.%s=?" % k
            a.append(q["f_" + k])
    if q.get("f_technicien") and staff(u):
        ou += " AND t.id IN (SELECT itil_id FROM itil_acteur WHERE role='attribue' AND utilisateur_id=?)"
        a.append(q["f_technicien"])
    if q.get("f_groupe") and staff(u):
        ou += " AND t.id IN (SELECT itil_id FROM itil_acteur WHERE role='attribue' AND groupe_id=?)"
        a.append(q["f_groupe"])
    if q.get("depuis"):
        ou += " AND t.ouvert>=?"
        a.append(ecrire_date(lire_date(q["depuis"])))
    if q.get("jusque"):
        ou += " AND t.ouvert<?"
        a.append(ecrire_date(lire_date(q["jusque"]) + dt.timedelta(1)))
    for mot in (q.get("q") or "").split()[:8]:
        x = "%" + sans_accent(mot) + "%"
        priv = "" if staff(u) else " AND e.prive=0"
        ou += " AND (sansaccent(t.titre) LIKE ? OR sansaccent(t.contenu) LIKE ? OR t.id=? OR EXISTS(SELECT 1 FROM itil_evt e WHERE e.itil_id=t.id AND sansaccent(e.contenu) LIKE ?%s))" % priv
        a += [x, x, mot.lstrip("#") if mot.lstrip("#").isdigit() else -1, x]
    tri = {"id": "t.id", "titre": "sansaccent(t.titre)", "statut": "t.statut", "priorite": "t.priorite", "ouvert": "t.ouvert", "modifie": "t.modifie", "ttr": "coalesce(t.ttr,'9999')",
           "categorie_id": "c.nom"}.get(q.get("tri"), "t.modifie")
    sens = "ASC" if q.get("sens") == "asc" else "DESC"
    taille = min(max(int(q.get("taille") or 25), 1), 100000 if q.get("_export") else 500)
    page = max(int(q.get("page") or 1), 1)
    total = val("SELECT count(*) FROM itil t WHERE " + ou, *a)
    r = tous("""SELECT t.id,t.genre,t.titre,t.type,t.statut,t.urgence,t.impact,t.priorite,t.ouvert,t.modifie,t.resolu,t.clos,t.pris,t.tto,t.ttr,t.source,t.supprime,t.note,
                t.prevu_debut,t.prevu_fin,t.categorie_id,c.nom AS categorie_id_lib FROM itil t LEFT JOIN categorie c ON c.id=t.categorie_id
                WHERE %s ORDER BY %s %s, t.id DESC LIMIT ? OFFSET ?""" % (ou, tri, sens), *a, taille, (page - 1) * taille)
    _acteurs_liste(r)
    for t in r:
        t["retard"] = retard(t, m)
    return {"total": total, "page": page, "taille": taille, "lignes": r}


def _acteurs_liste(r):
    par = {t["id"]: t for t in r}
    for t in r:
        t["demandeurs"], t["attribues"] = [], []
    ids = list(par)
    for k in range(0, len(ids), 500):
        lot = ids[k:k + 500]
        for x in tous("""SELECT a.itil_id,a.role,CASE WHEN a.groupe_id IS NOT NULL THEN g.nom ELSE CASE WHEN trim(coalesce(u.prenom,'')||' '||coalesce(u.nom,''))='' THEN u.login
                         ELSE trim(coalesce(u.prenom,'')||' '||coalesce(u.nom,'')) END END AS nom FROM itil_acteur a LEFT JOIN utilisateur u ON u.id=a.utilisateur_id
                         LEFT JOIN groupe g ON g.id=a.groupe_id WHERE a.role<>'observateur' AND a.itil_id IN (%s) ORDER BY a.id""" % ",".join("?" * len(lot)), *lot):
            par[x["itil_id"]]["demandeurs" if x["role"] == "demandeur" else "attribues"].append(x["nom"] or "?")


def detail(u, i):
    t = charger(u, i)
    s = staff(u)
    for k, c in (("categorie_id", "categorie"), ("lieu_id", "lieu"), ("cree_par", "utilisateur"), ("sla_id", "sla")):
        t[k + "_lib"] = objets.nom_ref(c, t[k])
    t["statut_lib"], t["retard"] = lib_statut(t["genre"], t["statut"]), retard(t)
    t["acteurs"] = acteurs(i)
    ev = tous("SELECT * FROM itil_evt WHERE itil_id=? ORDER BY date, id", i)
    if not s:
        ev = [e for e in ev if not e["prive"]]
    for e in ev:
        e["auteur"] = objets.nom_ref("utilisateur", e["auteur_id"]) or "MCIE ITSM"
        e["cible"] = objets.nom_ref("utilisateur", e["cible_id"])
        e["equipe"] = val("SELECT profil FROM utilisateur WHERE id=?", e["auteur_id"] or 0) in S.STAFF
        e["pour_moi"] = e["cible_id"] == u["id"]
    t["fil"] = ev
    t["documents"] = documents.liste(u, "itil", i)
    for d in t["documents"]:
        d["auteur"] = objets.nom_ref("utilisateur", d["auteur_id"])
    t["actifs"] = tous("SELECT a.id,a.nom,a.genre,a.modele,a.serie,a.ip FROM itil_actif x JOIN actif a ON a.id=x.actif_id WHERE x.itil_id=?", i)
    t["liens"] = tous("""SELECT id,genre,titre,statut FROM itil WHERE supprime=0 AND id IN (SELECT b FROM itil_lien WHERE a=? UNION SELECT a FROM itil_lien WHERE b=?)""", i, i) if s else []
    for l in t["liens"]:
        l["statut_lib"] = lib_statut(l["genre"], l["statut"])
    t["temps"] = sum(e["duree"] or 0 for e in ev if e["nature"] == "tache" and e["etat"] == "fait") if s else None
    t["historique"] = tous("SELECT date,auteur,action,detail FROM journal WHERE objet=? AND objet_id=? ORDER BY id DESC LIMIT 200", t["genre"], i) if s else []
    dem = implique(u, i, ("demandeur",))
    t["droits"] = dict(editer=agit(u) and t["statut"] != "clos", agir=agit(u), suivre=t["statut"] not in ("clos",) and (agit(u) or implique(u, i) or t["cree_par"] == u["id"]) and not (not agit(u) and t["statut"] == "resolu"),
                       repondre=t["statut"] == "resolu" and (dem or agit(u)), rouvrir=t["statut"] in ("clos", "refuse") and (agit(u) or (dem and bool(param("reouverture")))),
                       noter=t["statut"] == "clos" and dem and bool(param("satisfaction")) and t["genre"] == "ticket", corbeille=u["profil"] in S.CHEFS, demandeur=dem)
    if not s:
        t["cree_par_lib"] = t["cree_par_lib"] or ""
        for k in ("sla_id", "alerte"):
            t.pop(k, None)
    if s and t["statut"] not in S.TERMINES:
        mots = [m for m in re.findall(r"\w{4,}", sans_accent(t["titre"])) if m not in ("dans", "avec", "pour", "plus", "fonctionne", "probleme", "demande")][:6]
        if mots:
            t["aides"] = tous("SELECT id,nom FROM kb_article WHERE %s ORDER BY vues DESC LIMIT 5" % " OR ".join(["sansaccent(nom) LIKE ?"] * len(mots)), *["%" + m + "%" for m in mots])
    executer("UPDATE notif SET lu=1 WHERE utilisateur_id=? AND itil_id=? AND lu=0", u["id"], i)
    return t


# ------------------------------------------------------------------ notifications
PHRASES = {"creation": "Nouveau ticket", "attribution": "Ticket attribué", "suivi": "Nouveau message", "tache": "Tâche ajoutée", "solution": "Solution proposée", "statut": "Changement de statut",
           "accepte": "Solution acceptée, ticket clos", "refuse": "Ticket rouvert", "validation": "Votre accord est demandé", "valide": "Demande approuvée",
           "non_valide": "Demande refusée", "alerte": "Délai bientôt dépassé", "retard": "Délai dépassé", "cloture": "Ticket clos automatiquement"}


def _personnes(i, roles):
    r = {}
    for a in tous("SELECT * FROM itil_acteur WHERE itil_id=? AND role IN (%s)" % ",".join("?" * len(roles)), i, *roles):
        ids = [a["utilisateur_id"]] if a["utilisateur_id"] else [m["utilisateur_id"] for m in tous("SELECT utilisateur_id FROM membre WHERE groupe_id=?", a["groupe_id"])]
        for x in ids:
            p = un("SELECT * FROM utilisateur WHERE id=? AND actif=1", x)
            if p:
                r[x] = p
    return r


def notifier(i, quoi, auteur=None, texte="", interne=False, seulement=None):
    t = un("SELECT * FROM itil WHERE id=?", i)
    if seulement:
        uid, gid = seulement
        ids = [uid] if uid else [m["utilisateur_id"] for m in tous("SELECT utilisateur_id FROM membre WHERE groupe_id=?", gid)]
        gens = {x: un("SELECT * FROM utilisateur WHERE id=? AND actif=1", x) for x in ids}
    elif interne or quoi in ("alerte", "retard"):
        gens = _personnes(i, ("attribue",))
    elif quoi == "tache":
        gens = _personnes(i, ("attribue",))
    else:
        gens = _personnes(i, ROLES)
    if quoi in ("creation",) and not _personnes(i, ("attribue",)):
        for p in tous("SELECT * FROM utilisateur WHERE profil IN ('admin','superviseur','technicien') AND actif=1"):
            gens.setdefault(p["id"], p)
    phrase = PHRASES.get(quoi, quoi)
    if quoi == "statut":
        phrase = "Statut : " + lib_statut(t["genre"], t["statut"])
    for x, p in gens.items():
        if not p:
            continue
        soi = bool(auteur and auteur["id"] == x)
        if not soi:
            inserer("notif", dict(utilisateur_id=x, date=maintenant(), texte="%s · #%d %s" % (phrase, i, t["titre"][:120]), itil_id=i))
        if p["mail"] and (not soi or quoi == "creation"):
            courriel.pour_ticket(p["mail"], t, phrase, texte, nom_de(auteur) if auteur and not soi else "")
