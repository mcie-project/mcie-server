# -*- coding: utf-8 -*-
"""MCIE ITSM : tableau de bord, statistiques, planning, recherche globale."""
import datetime as dt

from . import itil, objets
from . import schema as S
from .core import Calendrier, Erreur, ecrire_date, lire_date, maintenant, param, sans_accent, tous, val

FINIS = "('resolu','clos','refuse')"


def annonces(u):
    m = maintenant()
    return tous("SELECT id,nom,niveau,contenu,debut,fin FROM annonce WHERE (coalesce(debut,'')='' OR debut<=?) AND (coalesce(fin,'')='' OR fin>=?)%s ORDER BY id DESC" % (
        "" if itil.staff(u) else " AND public=1"), m, m)


def compteurs(u):
    def n(v):
        return itil.lister(u, "ticket", {"vue": v, "taille": 1})["total"]
    if itil.staff(u):
        d = {v: n(v) for v in ("ouverts", "miens", "non_attribues", "retard")}
        for g in ("probleme", "changement"):
            d[g] = itil.lister(u, g, {"vue": "ouverts", "taille": 1})["total"]
    else:
        d = {"ouverts": n("ouverts")}
    d["valider"] = val("SELECT count(*) FROM itil_evt e JOIN itil t ON t.id=e.itil_id WHERE e.nature='validation' AND e.etat='attente' AND e.cible_id=? AND t.supprime=0", u["id"])
    d["notifs"] = val("SELECT count(*) FROM notif WHERE utilisateur_id=? AND lu=0", u["id"])
    return d


def tableau(u):
    d = dict(annonces=annonces(u), compteurs=compteurs(u))
    if not itil.staff(u):
        d["tickets"] = itil.lister(u, "ticket", {"taille": 6})["lignes"]
        d["materiel"] = tous("SELECT a.id,a.nom,a.genre,a.modele,a.serie FROM actif a WHERE utilisateur_id=? AND supprime=0", u["id"])
        d["faq"] = tous("SELECT id,nom,vues FROM kb_article WHERE faq=1 ORDER BY vues DESC, id DESC LIMIT 6")
        d["a_noter"] = tous("SELECT id,titre FROM itil WHERE genre='ticket' AND statut='clos' AND note IS NULL AND supprime=0 AND clos>=? AND id IN (SELECT itil_id FROM itil_acteur WHERE role='demandeur' AND utilisateur_id=?) ORDER BY clos DESC LIMIT 3",
                            ecrire_date(dt.datetime.now() - dt.timedelta(30)), u["id"]) if param("satisfaction") else []
        return d
    d["statuts"] = {r["statut"]: r["n"] for r in tous("SELECT statut, count(*) n FROM itil WHERE genre='ticket' AND supprime=0 GROUP BY statut")}
    d["urgents"] = itil.lister(u, "ticket", {"vue": "ouverts", "tri": "priorite", "sens": "desc", "taille": 8})["lignes"]
    d["miens"] = itil.lister(u, "ticket", {"vue": "miens", "tri": "ttr", "sens": "asc", "taille": 8})["lignes"]
    d["parc"] = {r["genre"]: r["n"] for r in tous("SELECT genre, count(*) n FROM actif WHERE supprime=0 GROUP BY genre")}
    d["parc"]["logiciel"] = val("SELECT count(*) FROM logiciel")
    j = param("alerte_jours")
    lim, auj = (dt.date.today() + dt.timedelta(j)).isoformat(), dt.date.today().isoformat()
    ech = []
    for cle, col, lib in (("licence", "expiration", "Licence"), ("contrat", "fin", "Contrat"), ("certificat", "expiration", "Certificat ou domaine")):
        ech += [dict(r, objet=cle, lib=lib, depasse=r["date"] < auj) for r in tous("SELECT id,nom,%s AS date FROM %s WHERE %s<>'' AND %s<=?%s" % (col, cle, col, col, " AND coalesce(tacite,0)=0" if cle == "contrat" else ""), lim)]
    ech += [dict(r, objet=r["genre"], lib="Garantie", depasse=False) for r in tous("SELECT id,nom,genre,fin_garantie AS date FROM actif WHERE supprime=0 AND fin_garantie>=? AND fin_garantie<=?", auj, lim)]
    d["echeances"] = sorted(ech, key=lambda x: x["date"])[:12]
    d["stock"] = tous("SELECT id,nom,stock,seuil FROM consommable WHERE coalesce(seuil,0)>0 AND coalesce(stock,0)<=seuil ORDER BY stock LIMIT 8")
    d["interdits"] = tous("SELECT l.id,l.nom,count(DISTINCT i.actif_id) n FROM logiciel l JOIN installation i ON i.logiciel_id=l.id JOIN actif a ON a.id=i.actif_id AND a.supprime=0 WHERE l.interdit=1 GROUP BY l.id LIMIT 8")
    d["licences"] = [r for r in tous("""SELECT l.id,l.nom,l.nombre,(SELECT count(DISTINCT i.actif_id) FROM installation i JOIN actif a ON a.id=i.actif_id AND a.supprime=0 WHERE i.logiciel_id=l.logiciel_id) utilisees
                        FROM licence l WHERE l.nombre>0 AND l.logiciel_id IS NOT NULL AND l.type IN ('Par poste','Volume','OEM','Abonnement')""") if r["utilisees"] > r["nombre"]][:8]
    d["jours"] = _par_periode(dt.date.today() - dt.timedelta(13), dt.date.today(), "jour")
    muets = ecrire_date(dt.datetime.now() - dt.timedelta(30))
    d["agents"] = dict(total=val("SELECT count(*) FROM agent"), muets=val("SELECT count(*) FROM agent WHERE contact<?", muets))
    return d


def _par_periode(a, b, pas):
    f = {"jour": 10, "mois": 7}[pas]
    o = {r["k"]: r["n"] for r in tous("SELECT substr(ouvert,1,%d) k,count(*) n FROM itil WHERE genre='ticket' AND supprime=0 AND ouvert>=? GROUP BY k" % f, a.isoformat())}
    r = {x["k"]: x["n"] for x in tous("SELECT substr(resolu,1,%d) k,count(*) n FROM itil WHERE genre='ticket' AND supprime=0 AND resolu>=? GROUP BY k" % f, a.isoformat())}
    s, d, vus = [], a, set()
    while d <= b:
        k = d.isoformat()[:f]
        if k not in vus:
            vus.add(k)
            s.append(dict(k=k, ouverts=o.get(k, 0), resolus=r.get(k, 0)))
        d += dt.timedelta(1)
    return s


def statistiques(u, q):
    if not itil.staff(u):
        raise Erreur("Accès refusé.", 403)
    b = lire_date(q["jusque"]).date() if q.get("jusque") else dt.date.today()
    a = lire_date(q["depuis"]).date() if q.get("depuis") else b - dt.timedelta(90)
    if a > b:
        raise Erreur("La date de début est après la date de fin.")
    fin = (b + dt.timedelta(1)).isoformat()
    t = tous("SELECT * FROM itil WHERE genre='ticket' AND supprime=0 AND ouvert>=? AND ouvert<?", a.isoformat(), fin)
    cal = Calendrier()
    res = [x for x in t if x["resolu"]]
    dur = sorted(cal.entre(lire_date(x["ouvert"]), lire_date(x["resolu"])) for x in res)
    pris = [cal.entre(lire_date(x["ouvert"]), lire_date(x["pris"])) for x in t if x["pris"]]
    sla = [x for x in res if x["ttr"]]
    notes = [x["note"] for x in t if x["note"]]

    def grouper(req, *args):
        return tous(req, a.isoformat(), fin, *args)
    base = "t.genre='ticket' AND t.supprime=0 AND t.ouvert>=? AND t.ouvert<?"
    nom = "CASE WHEN trim(coalesce(u.prenom,'')||' '||coalesce(u.nom,''))='' THEN u.login ELSE trim(coalesce(u.prenom,'')||' '||coalesce(u.nom,'')) END"
    tech = grouper("""SELECT u.id, %s nom, count(DISTINCT t.id) n, count(DISTINCT CASE WHEN t.resolu<>'' THEN t.id END) resolus,
                      count(DISTINCT CASE WHEN t.resolu<>'' AND t.ttr<>'' AND t.resolu>t.ttr THEN t.id END) retards FROM itil t JOIN itil_acteur x ON x.itil_id=t.id AND x.role='attribue' JOIN utilisateur u ON u.id=x.utilisateur_id
                      WHERE %s GROUP BY u.id ORDER BY n DESC LIMIT 20""" % (nom, base))
    for x in tech:
        x["minutes"] = val("SELECT coalesce(sum(duree),0) FROM itil_evt WHERE nature='tache' AND etat='fait' AND cible_id=? AND date>=? AND date<?", x["id"], a.isoformat(), fin)
    return dict(
        depuis=a.isoformat(), jusque=b.isoformat(), ouverts=len(t), resolus=len(res), en_cours=len(t) - len(res),
        delai_moyen=sum(dur) // len(dur) if dur else None, delai_median=dur[len(dur) // 2] if dur else None, prise_moyenne=sum(pris) // len(pris) if pris else None,
        sla_respect=round(100 * sum(1 for x in sla if x["resolu"] <= x["ttr"]) / len(sla)) if sla else None, satisfaction=round(sum(notes) / len(notes), 1) if notes else None, avis=len(notes),
        periode=_par_periode(a, b, "jour" if (b - a).days <= 45 else "mois"), incidents=sum(1 for x in t if x["type"] == "incident"), demandes=sum(1 for x in t if x["type"] == "demande"),
        categories=grouper("SELECT coalesce(c.nom,'Sans catégorie') nom, count(*) n FROM itil t LEFT JOIN categorie c ON c.id=t.categorie_id WHERE %s GROUP BY 1 ORDER BY n DESC LIMIT 12" % base),
        priorites=[dict(nom=S.PRIORITES[p], n=sum(1 for x in t if x["priorite"] == p)) for p in (6, 5, 4, 3, 2, 1)],
        sources=[dict(nom=l, n=n) for k, l in S.SOURCES.items() for n in [sum(1 for x in t if x["source"] == k)] if n],
        lieux=grouper("SELECT coalesce(l.nom,'Sans lieu') nom, count(*) n FROM itil t LEFT JOIN lieu l ON l.id=t.lieu_id WHERE %s GROUP BY 1 ORDER BY n DESC LIMIT 10" % base),
        demandeurs=grouper("SELECT %s nom, count(DISTINCT t.id) n FROM itil t JOIN itil_acteur x ON x.itil_id=t.id AND x.role='demandeur' JOIN utilisateur u ON u.id=x.utilisateur_id WHERE %s GROUP BY u.id ORDER BY n DESC LIMIT 10" % (nom, base)),
        actifs=grouper("SELECT a.id,a.genre,a.nom, count(DISTINCT t.id) n FROM itil t JOIN itil_actif x ON x.itil_id=t.id JOIN actif a ON a.id=x.actif_id WHERE %s GROUP BY a.id ORDER BY n DESC LIMIT 10" % base),
        techniciens=tech)


def planning(u, q):
    a = lire_date(q.get("depuis") or dt.date.today().isoformat())
    b = lire_date(q["jusque"]) if q.get("jusque") else a + dt.timedelta(7)
    x, y = ecrire_date(a), ecrire_date(b)
    r = [dict(e, quoi="reservation", nom="%s · %s" % (objets.nom_ref("actif", e["actif_id"]), objets.nom_ref("utilisateur", e["utilisateur_id"]))) for e in tous("SELECT id,actif_id,utilisateur_id,debut,fin FROM reservation WHERE debut<? AND fin>?", y, x)
         if itil.staff(u) or e["utilisateur_id"] == u["id"]]
    if itil.staff(u):
        qui, args = "", []
        if q.get("qui"):
            qui, args = " AND %s=?", [q["qui"]]
        r = [e for e in r if not q.get("qui") or str(e["utilisateur_id"]) == q["qui"]]
        for e in tous("SELECT e.id,e.itil_id,e.debut,e.fin,e.etat,e.contenu,e.cible_id,t.titre,t.genre FROM itil_evt e JOIN itil t ON t.id=e.itil_id WHERE t.supprime=0 AND e.nature='tache' AND e.debut<? AND e.fin>?" + (qui % "e.cible_id" if qui else ""), y, x, *args):
            r.append(dict(e, quoi="tache", nom="#%d %s" % (e["itil_id"], e["titre"]), qui=objets.nom_ref("utilisateur", e["cible_id"])))
        for e in tous("SELECT p.id,p.nom,p.debut,p.fin,p.etat,p.projet_id,p.utilisateur_id FROM projet_tache p WHERE p.debut<? AND p.fin>?" + (qui % "p.utilisateur_id" if qui else ""), y, x, *args):
            r.append(dict(e, quoi="projet", qui=objets.nom_ref("utilisateur", e["utilisateur_id"])))
        if not qui:
            for e in tous("SELECT id,titre nom,prevu_debut debut,coalesce(prevu_fin,prevu_debut) fin FROM itil WHERE genre='changement' AND supprime=0 AND statut NOT IN ('refuse') AND prevu_debut<? AND coalesce(prevu_fin,prevu_debut)>=?", y, x):
                r.append(dict(e, quoi="changement"))
    return sorted(r, key=lambda e: e["debut"])


def recherche(u, texte):
    texte = (texte or "").strip()
    if len(texte.lstrip("#")) < 1:
        return []
    r = [dict(quoi=t["genre"], id=t["id"], nom="#%d %s" % (t["id"], t["titre"]), plus=itil.lib_statut(t["genre"], t["statut"])) for g in (S.ITIL if itil.staff(u) else ("ticket",)) for t in itil.lister(u, g, {"q": texte, "taille": 8})["lignes"]]
    if itil.staff(u):
        for cle in list(S.GENRES) + ["logiciel", "licence", "contrat", "fournisseur", "utilisateur", "projet", "kb_article"]:
            for x in objets.lister(u, cle, {"q": texte, "taille": 5})["lignes"]:
                r.append(dict(quoi=cle, id=x["id"], nom=x.get("nom") if cle != "utilisateur" else (("%s %s" % (x.get("prenom") or "", x.get("nom") or "")).strip() or x["login"]),
                              plus=x.get("serie") or x.get("login") or x.get("numero") or ""))
    else:
        r += [dict(quoi="kb_article", id=x["id"], nom=x["nom"], plus="FAQ") for x in faq(u, texte)[:8]]
    return r


def faq(u, texte="", cat=None):
    ou, a = "1=1" if itil.staff(u) else "k.faq=1", []
    for m in texte.split()[:6]:
        ou += " AND (sansaccent(k.nom) LIKE ? OR sansaccent(k.contenu) LIKE ?)"
        a += ["%" + sans_accent(m) + "%"] * 2
    if cat:
        ou += " AND k.categorie_id=?"
        a.append(cat)
    return tous("SELECT k.id,k.nom,k.faq,k.vues,k.modifie,k.categorie_id,c.nom categorie,substr(k.contenu,1,180) extrait FROM kb_article k LEFT JOIN categorie c ON c.id=k.categorie_id WHERE %s ORDER BY k.vues DESC, k.id DESC LIMIT 200" % ou, *a)
