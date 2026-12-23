# -*- coding: utf-8 -*-
"""MCIE ITSM : listes, fiches, exports et imports de tous les objets décrits dans schema.py."""
import csv
import io
import re

from . import schema as S
from .core import (Erreur, controler_mdp, ecrire_date, executer, hacher, inserer, journal, lire_date, maintenant, modifier, nom_de, tous, tx,
                   un, val)

LIBELLE = {   # comment nommer un objet désigné par une référence
    "utilisateur": "trim(coalesce(prenom,'')||' '||coalesce(nom,''))",
}


def objet(cle):
    o = S.OBJETS.get(cle)
    if not o:
        raise Erreur("Objet inconnu : %s" % cle, 404)
    return o


def peut(u, o, ecrire=False):
    return u["profil"] in (o["ecrire"] if ecrire else o["lire"])


def exiger(u, o, ecrire=False):
    if not peut(u, o, ecrire):
        raise Erreur("Accès refusé avec votre profil.", 403)


def est_staff(u):
    return u["profil"] in S.STAFF


def titre_sql(cle):
    o = S.OBJETS[cle]
    if cle == "utilisateur":
        return "CASE WHEN %s='' THEN login ELSE %s END" % (LIBELLE["utilisateur"], LIBELLE["utilisateur"])
    return o["titre"]


def nom_ref(cle, i):
    if not i:
        return ""
    o = S.OBJETS[cle]
    return val("SELECT %s FROM %s WHERE id=?" % (titre_sql(cle), o["table"]), i) or ""


def _filtre_perso(u, o):
    """Restrictions propres à l'utilisateur (SQL, arguments)."""
    if o["cle"] == "reservation" and not est_staff(u):
        return " AND t.utilisateur_id=?", [u["id"]]
    if o["cle"] in ("catalogue",) and not est_staff(u):
        return " AND t.actif=1", []
    if o["cle"] == "categorie" and not est_staff(u):
        return " AND t.visible=1", []
    return "", []


def lister(u, cle, q):
    o = objet(cle)
    exiger(u, o)
    champs = [c for c in o["champs"] if c["type"] != "password" and not (c.get("secret_lecture") and u["profil"] == "observateur")]
    joins, cols, chercher, noms = [], ["t.id"], [], {}
    for i, c in enumerate(champs):
        n = c["nom"]
        if c["type"] == "ref":
            v = S.OBJETS[c["vers"]]
            joins.append("LEFT JOIN %s r%d ON r%d.id=t.%s" % (v["table"], i, i, n))
            e = titre_sql(c["vers"])
            e = re.sub(r"\b(prenom|nom|login|debut)\b", r"r%d.\1" % i, e)
            cols += ["t." + n, "%s AS %s_lib" % (e, n)]
            chercher.append(e)
            noms[n] = e
        else:
            cols.append("t." + n)
            noms[n] = "t." + n
            if c["type"] in ("text", "textarea", "email"):
                chercher.append("t." + n)
    cols += ["t.cree", "t.modifie"] + (["t.genre", "t.supprime", "t.inventaire_date"] if o["table"] == "actif" else [])
    ou, args = "1=1", []
    if o.get("genre"):
        ou += " AND t.genre=?"
        args.append(o["genre"])
    if o.get("corbeille"):
        ou += " AND t.supprime=?"
        args.append(1 if q.get("corbeille") == "1" else 0)
    fs, fa = _filtre_perso(u, o)
    ou += fs
    args += fa
    for mot in (q.get("q") or "").split()[:8]:
        ou += " AND (%s)" % " OR ".join("sansaccent(%s) LIKE ?" % x for x in chercher)
        from .core import sans_accent
        args += ["%" + sans_accent(mot) + "%"] * len(chercher)
    for k, v in q.items():
        if k.startswith("f_") and v != "" and any(c["nom"] == k[2:] for c in champs):
            if v == "vide":
                ou += " AND coalesce(t.%s,'')=''" % k[2:]
            else:
                ou += " AND t.%s=?" % k[2:]
                args.append(v)
    if o["cle"] in ("licence", "contrat", "certificat") or o["table"] == "actif":
        fin = {"licence": "expiration", "certificat": "expiration", "contrat": "fin"}.get(o["cle"], "fin_garantie")
        if q.get("echeance"):
            ou += " AND t.%s<>'' AND t.%s<=date('now','localtime',?)" % (fin, fin)
            args.append("+%d days" % int(q["echeance"]))
    tri = noms.get(q.get("tri") or o["tri"], "t.modifie" if q.get("tri") == "modifie" else noms.get(o["tri"], "t.id"))
    typ_tri = next((c["type"] for c in champs if noms.get(c["nom"]) == tri), "")
    if typ_tri not in ("int", "money", "bool"):
        tri = "sansaccent(%s)" % tri
    sens = "DESC" if q.get("sens") == "desc" else "ASC"
    base = " FROM %s t %s WHERE %s" % (o["table"], " ".join(joins), ou)
    total = val("SELECT count(*)" + base, *args)
    taille = min(max(int(q.get("taille") or 25), 1), 100000 if q.get("_export") else 500)
    page = max(int(q.get("page") or 1), 1)
    lignes = tous("SELECT %s%s ORDER BY %s %s, t.id LIMIT ? OFFSET ?" % (", ".join(cols), base, tri, sens), *args, taille, (page - 1) * taille)
    if cle == "licence" and lignes:
        for l in lignes:
            l["utilisees"] = val("SELECT count(DISTINCT actif_id) FROM installation WHERE logiciel_id=?", l["logiciel_id"]) if l["logiciel_id"] else 0
    if cle == "logiciel":
        for l in lignes:
            l["installations"] = val("SELECT count(DISTINCT i.actif_id) FROM installation i JOIN actif a ON a.id=i.actif_id WHERE a.supprime=0 AND i.logiciel_id=?", l["id"])
    return {"total": total, "page": page, "taille": taille, "lignes": lignes}


def lire(u, cle, i):
    o = objet(cle)
    exiger(u, o)
    d = un("SELECT * FROM %s WHERE id=?" % o["table"], i)
    if not d or (o.get("genre") and d["genre"] != o["genre"]):
        raise Erreur("%s introuvable." % o["lib"], 404)
    if cle == "reservation" and not est_staff(u) and d["utilisateur_id"] != u["id"]:
        raise Erreur("Accès refusé.", 403)
    for k in ("mdp_hash", "totp", "prefs", "dn", "inventaire_auto"):
        d.pop(k, None)
    for c in o["champs"]:
        if c["type"] == "ref":
            d[c["nom"] + "_lib"] = nom_ref(c["vers"], d.get(c["nom"]))
        if c.get("secret_lecture") and u["profil"] == "observateur" and d.get(c["nom"]):
            d[c["nom"]] = "••••"
    d["_titre"] = nom_ref(cle, i)
    return d


def _convertir(c, v):
    """Valide une valeur reçue selon le type du champ."""
    t, lib = c["type"], c["lib"]
    if v is None or v == "":
        return None if t not in ("bool",) else 0
    if t == "bool":
        return 0 if str(v).strip().lower() in ("0", "non", "false", "no", "faux", "") else 1
    if t == "int":
        try:
            return int(float(str(v).replace(" ", "").replace("\u202f", "").replace("\xa0", "").replace(",", ".")))
        except ValueError:
            raise Erreur("« %s » : nombre attendu." % lib)
    if t == "money":
        try:
            return float(re.sub(r"[\s€\u202f\xa0]", "", str(v)).replace(",", "."))
        except ValueError:
            raise Erreur("« %s » : montant attendu." % lib)
    if t == "ref":
        try:
            i = int(v)
        except (TypeError, ValueError):
            raise Erreur("« %s » : référence invalide." % lib)
        if not val("SELECT 1 FROM %s WHERE id=?" % S.OBJETS[c["vers"]]["table"], i):
            raise Erreur("« %s » : élément introuvable." % lib)
        return i
    if t == "date":
        return ecrire_date(lire_date(v))[:10]
    if t == "datetime":
        return ecrire_date(lire_date(v))
    v = str(v).replace("\r\n", "\n").strip()
    if t == "select" and v not in [str(x[0]) for x in c["options"]]:
        raise Erreur("« %s » : valeur non prévue (%s)." % (lib, v[:60]))
    if t == "email" and not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+", v):
        raise Erreur("« %s » : adresse invalide." % lib)
    if t == "text" and len(v) > 1000:
        raise Erreur("« %s » : texte trop long." % lib)
    return v[:200000]


def _fin_garantie(d, avant):
    if not d.get("fin_garantie", avant.get("fin_garantie")):
        a, m = d.get("date_achat", avant.get("date_achat")), d.get("garantie_mois", avant.get("garantie_mois"))
        if a and m:
            x = lire_date(a)
            mois = x.month - 1 + int(m)
            an, mo = x.year + mois // 12, mois % 12 + 1
            import calendar
            d["fin_garantie"] = "%04d-%02d-%02d" % (an, mo, min(x.day, calendar.monthrange(an, mo)[1]))


def enregistrer(u, cle, donnees, i=None):
    o = objet(cle)
    exiger(u, o, True)
    avant = lire(u, cle, i) if i else {}
    d = {}
    for c in o["champs"]:
        n = c["nom"]
        if c.get("lecture") or c["type"] == "password":
            continue
        if n in donnees:
            d[n] = _convertir(c, donnees[n])
        elif not i and "defaut" in c:
            d[n] = c["defaut"]
        if c.get("requis") and (n in d or not i) and d.get(n) in (None, ""):
            raise Erreur("« %s » est obligatoire." % c["lib"])
        if c["type"] == "ref" and i and d.get(n) == i and S.OBJETS[c["vers"]]["table"] == o["table"]:
            raise Erreur("« %s » : un élément ne peut pas se désigner lui-même." % c["lib"])
    if o["table"] == "actif":
        _fin_garantie(d, avant)
        if not i:
            d["genre"], d["supprime"] = o.get("genre") or "ordinateur", 0
    if cle in ("categorie", "lieu") and i and d.get("parent_id"):
        p, vus = d["parent_id"], set()
        while p and p not in vus:
            if p == i:
                raise Erreur("Boucle dans l'arborescence.")
            vus.add(p)
            p = val("SELECT parent_id FROM %s WHERE id=?" % o["table"], p)
    if cle == "utilisateur":
        _controle_utilisateur(u, d, donnees, avant, i)
    if cle == "reservation":
        _controle_reservation(u, d, avant, i)
    if cle == "regle" and d.get("test", avant.get("test")) == "regex":
        try:
            re.compile(d.get("valeur", avant.get("valeur")) or "")
        except re.error as e:
            raise Erreur("Expression invalide : %s" % e)
    if cle == "catalogue" and "questions" in d:
        lire_questions(d["questions"])
    d["modifie"] = maintenant()
    with tx():
        if i:
            chang = {k: v for k, v in d.items() if k not in ("modifie", "mdp_hash") and (avant.get(k) or None) != (v or None)}
            modifier(o["table"], i, d)
            if o.get("journal") and (chang or "mdp_hash" in d):
                det = []
                for c in o["champs"]:
                    if c["nom"] in chang and not c.get("secret_lecture"):
                        x, y = avant.get(c["nom"]), chang[c["nom"]]
                        if c["type"] == "ref":
                            x, y = avant.get(c["nom"] + "_lib"), nom_ref(c["vers"], y)
                        det.append("%s : %s → %s" % (c["lib"], str(x or "∅")[:120], str(y or "∅")[:120]))
                if "mdp_hash" in d:
                    det.append("Mot de passe changé")
                journal(u, "modification", cle, i, "\n".join(det))
        else:
            d["cree"] = d["modifie"]
            i = inserer(o["table"], d)
            if o.get("journal"):
                journal(u, "création", cle, i, nom_ref(cle, i))
        if cle == "utilisateur" and ("mdp_hash" in d or d.get("actif") == 0):
            executer("DELETE FROM session WHERE utilisateur_id=? AND jeton<>?", i, u.get("_session") or "")
    return i


def _controle_utilisateur(u, d, donnees, avant, i):
    if "login" in d and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._@-]{0,79}", d["login"] or ""):
        raise Erreur("Identifiant invalide : lettres, chiffres, point, tiret, @ (80 caractères maximum).")
    if "login" in d and val("SELECT 1 FROM utilisateur WHERE login=? COLLATE NOCASE AND id<>?", d["login"], i or 0):
        raise Erreur("Cet identifiant existe déjà.")
    if donnees.get("mdp"):
        if avant.get("source") == "annuaire":
            raise Erreur("Le mot de passe de ce compte est géré par l'annuaire LDAP.")
        controler_mdp(donnees["mdp"], d.get("login") or avant.get("login"))
        d["mdp_hash"] = hacher(donnees["mdp"])
    if not i:
        d["source"] = d.get("source") or "local"
    if i and avant.get("profil") == "admin" and (d.get("profil", "admin") != "admin" or d.get("actif", 1) == 0):
        if not val("SELECT 1 FROM utilisateur WHERE profil='admin' AND actif=1 AND id<>?", i):
            raise Erreur("Il doit rester au moins un administrateur actif.")


def _controle_reservation(u, d, avant, i):
    if not est_staff(u) or not d.get("utilisateur_id", avant.get("utilisateur_id")):
        d["utilisateur_id"] = u["id"]
    a, b = d.get("debut", avant.get("debut")), d.get("fin", avant.get("fin"))
    m = d.get("actif_id", avant.get("actif_id"))
    if not a or not b or a >= b:
        raise Erreur("La fin de la réservation doit être après le début.")
    if not val("SELECT 1 FROM actif WHERE id=? AND reservable=1 AND supprime=0", m):
        raise Erreur("Ce matériel n'est pas réservable.")
    x = un("SELECT * FROM reservation WHERE actif_id=? AND id<>? AND debut<? AND fin>?", m, i or 0, b, a)
    if x:
        raise Erreur("Matériel déjà réservé du %s au %s." % (x["debut"][:16], x["fin"][:16]))


def lire_questions(texte):
    """« Libellé | type | obligatoire | choix1 ; choix2 » : une question par ligne."""
    r = []
    for l in (texte or "").splitlines():
        if not l.strip():
            continue
        p = [x.strip() for x in l.split("|")] + ["", "", ""]
        typ = (p[1] or "texte").lower()
        if typ not in ("texte", "zone", "nombre", "date", "liste", "case"):
            raise Erreur("Question « %s » : type inconnu « %s »." % (p[0], typ))
        ch = [x.strip() for x in p[3].split(";") if x.strip()]
        if typ == "liste" and not ch:
            raise Erreur("Question « %s » : indiquez les choix séparés par « ; »." % p[0])
        r.append(dict(lib=p[0], type=typ, requis=p[2].lower() in ("oui", "o", "1", "obligatoire"), choix=ch))
    return r


# tables où un objet peut être utilisé : (table, colonne)
def _usages(cle):
    o, r = S.OBJETS[cle], []
    for p in S.OBJETS.values():
        for c in p["champs"]:
            if c["type"] == "ref" and S.OBJETS[c["vers"]]["table"] == o["table"]:
                r.append((p["table"], c["nom"], p["libs"]))
    if o["table"] == "utilisateur":
        r += [("itil_acteur", "utilisateur_id", "Tickets"), ("itil_evt", "auteur_id", "Suivis"), ("itil", "cree_par", "Tickets")]
    if o["table"] == "groupe":
        r += [("itil_acteur", "groupe_id", "Tickets"), ("membre", "groupe_id", "Membres")]
    if o["table"] == "categorie":
        r += [("itil", "categorie_id", "Tickets")]
    if o["table"] == "lieu":
        r += [("itil", "lieu_id", "Tickets")]
    if o["table"] == "sla":
        r += [("itil", "sla_id", "Tickets")]
    if o["table"] == "catalogue":
        r += [("itil", "catalogue_id", "Tickets")]
    vus, s = set(), []
    for t, c, l in r:
        if (t, c) not in vus:
            vus.add((t, c))
            s.append((t, c, l))
    return s


def supprimer(u, cle, i, definitif=False):
    o = objet(cle)
    exiger(u, o, True)
    d = lire(u, cle, i)
    nom = d["_titre"]
    if cle == "utilisateur" and i == u["id"]:
        raise Erreur("Vous ne pouvez pas supprimer votre propre compte.")
    with tx():
        if o.get("corbeille") and not d["supprime"]:
            modifier(o["table"], i, {"supprime": 1, "modifie": maintenant()})
            journal(u, "mise à la corbeille", cle, i, nom)
            return "« %s » mis à la corbeille." % nom
        if o.get("corbeille") and u["profil"] not in S.CHEFS:
            raise Erreur("La suppression définitive est réservée aux superviseurs.", 403)
        pris = [(l, n) for t, c, l in _usages(cle) for n in [val("SELECT count(*) FROM %s WHERE %s=?" % (t, c), i)] if n]
        if o["table"] == "actif":
            for r in ("DELETE FROM installation WHERE actif_id=?", "DELETE FROM itil_actif WHERE actif_id=?", "DELETE FROM reservation WHERE actif_id=?",
                      "UPDATE agent SET actif_id=NULL WHERE actif_id=?"):
                executer(r, i)
            executer("DELETE FROM relation WHERE a=? OR b=?", i, i)
        elif cle == "projet":
            executer("DELETE FROM projet_tache WHERE projet_id=?", i)
        elif cle == "logiciel":
            executer("DELETE FROM installation WHERE logiciel_id=?", i)
            executer("UPDATE licence SET logiciel_id=NULL WHERE logiciel_id=?", i)
        elif pris:
            conseil = " Désactivez plutôt le compte." if cle == "utilisateur" else ""
            raise Erreur("« %s » est encore utilisé (%s).%s" % (nom, ", ".join("%s : %d" % x for x in pris[:5]), conseil))
        if cle == "utilisateur":
            for t in ("membre", "session", "jeton_api", "notif"):
                executer("DELETE FROM %s WHERE utilisateur_id=?" % t, i)
        from .documents import supprimer_tout
        supprimer_tout("actif" if o["table"] == "actif" else cle, i)
        executer("DELETE FROM %s WHERE id=?" % o["table"], i)
        if o.get("journal"):
            journal(u, "suppression", cle, i, nom)
    return "« %s » supprimé." % nom


def restaurer(u, cle, i):
    o = objet(cle)
    exiger(u, o, True)
    lire(u, cle, i)
    modifier(o["table"], i, {"supprime": 0, "modifie": maintenant()})
    journal(u, "sortie de la corbeille", cle, i)


def choix(u, cle, q):
    """Liste courte pour les champs de sélection."""
    o = objet(cle)
    if not peut(u, o) and cle not in ("lieu", "actif", "utilisateur"):
        raise Erreur("Accès refusé.", 403)
    ou, a = "1=1", []
    t = titre_sql(cle)
    if o["table"] == "actif":
        ou += " AND supprime=0"
        if o.get("genre"):
            ou += " AND genre=?"
            a.append(o["genre"])
        if q.get("filtre") == "reservable":
            ou += " AND reservable=1"
        elif not est_staff(u):
            ou += " AND utilisateur_id=?"
            a.append(u["id"])
    if cle == "utilisateur":
        ou += " AND actif=1"
        if q.get("filtre") == "staff":
            ou += " AND profil IN ('admin','superviseur','technicien')"
        elif not est_staff(u):
            ou += " AND id=?"
            a.append(u["id"])
    if cle == "groupe" and q.get("filtre") == "assignable":
        ou += " AND assignable=1"
    if cle == "categorie" and not est_staff(u):
        ou += " AND visible=1"
    from .core import sans_accent
    for m in (q.get("q") or "").split()[:5]:
        x = "%" + sans_accent(m) + "%"
        if cle == "utilisateur":
            ou += " AND (sansaccent(%s) LIKE ? OR login LIKE ?)" % t
            a += [x, x]
        elif o["table"] == "actif":
            ou += " AND (sansaccent(nom) LIKE ? OR sansaccent(serie) LIKE ? OR sansaccent(modele) LIKE ?)"
            a += [x, x, x]
        else:
            ou += " AND sansaccent(%s) LIKE ?" % t
            a.append(x)
    sup = {"actif": "coalesce(modele,'')||CASE WHEN coalesce(serie,'')<>'' THEN ' · '||serie ELSE '' END", "utilisateur": "login"}.get(o["table"], "''")
    if cle == "utilisateur" and not est_staff(u):
        sup = "''"
    return tous("SELECT id, %s AS nom, %s AS plus%s FROM %s WHERE %s ORDER BY sansaccent(%s) LIMIT 60" % (
        t, sup, ", genre" if o["table"] == "actif" else "", o["table"], ou, t), *a)


# ------------------------------------------------------------------ CSV
def _cellule(v):
    """Neutralise les formules (Excel exécute une cellule qui commence par = + - @)."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "@", "\t", "\r") or (s[:1] == "-" and not re.fullmatch(r"-[\d.,]+", s)) else s


def exporter(u, cle, q):
    o = objet(cle)
    r = lister(u, cle, dict(q, taille=100000, page=1, _export=1))
    champs = [c for c in o["champs"] if c["type"] != "password" and not (c.get("secret_lecture") and u["profil"] == "observateur")]
    s = io.StringIO()
    w = csv.writer(s, delimiter=";", lineterminator="\r\n")
    w.writerow(["ID"] + [c["lib"] for c in champs])
    for l in r["lignes"]:
        x = [l["id"]]
        for c in champs:
            v = l.get(c["nom"])
            if c["type"] == "ref":
                v = l.get(c["nom"] + "_lib")
            elif c["type"] == "bool":
                v = "Oui" if v else "Non"
            elif c["type"] == "select":
                v = dict((str(a), b) for a, b in c["options"]).get(str(v), v)
            x.append(_cellule(v))
        w.writerow(x)
    return "\ufeff" + s.getvalue()


ALIAS = {   # intitulés des exports GLPI (interface en français ou en anglais)
    "nom": ["name", "nom"], "serie": ["numero de serie", "serial number", "serial"], "inventaire": ["numero d'inventaire", "inventory number", "otherserial"],
    "statut_id": ["statut", "status", "etat"], "type_id": ["type"], "fabricant_id": ["fabricant", "manufacturer", "editeur", "publisher"],
    "modele": ["modele", "model"], "lieu_id": ["lieu", "location"], "utilisateur_id": ["utilisateur", "user", "alternate username", "usager"],
    "groupe_id": ["groupe", "group"], "technicien_id": ["technicien responsable", "technicien responsable du materiel", "technician in charge"],
    "os": ["systeme d'exploitation - nom", "systeme d'exploitation", "operating system - name", "operating system"],
    "ip": ["ip", "adresse ip", "ip address"], "mac": ["mac", "adresse mac", "mac address"], "commentaire": ["commentaires", "comments", "comment", "commentaire"],
    "date_achat": ["date d'achat", "date of purchase"], "processeur": ["processeur", "processor"], "login": ["identifiant", "login"], "prenom": ["prenom", "first name", "firstname"],
    "mail": ["adresses de messagerie", "adresse de messagerie", "e-mail", "email", "courriel", "emails"], "telephone": ["telephone", "phone"], "profil": ["profil", "profile"],
}


def importer(u, cle, texte, simuler=True):
    """Import CSV (exports GLPI, Excel ou MCIE ITSM). Les listes manquantes sont créées ; les doublons sont mis à jour."""
    from .core import sans_accent
    o = objet(cle)
    exiger(u, o, True)
    texte = texte.lstrip("\ufeff")
    tete = texte.split("\n", 1)[0]
    sep = max(";,\t", key=tete.count)
    lignes = list(csv.reader(io.StringIO(texte), delimiter=sep))
    if len(lignes) < 2:
        raise Erreur("Fichier vide, ou une seule ligne.")
    if len(lignes) > 20001:
        raise Erreur("20 000 lignes maximum par import.")
    norme = [sans_accent(x).strip().replace("’", "'") for x in lignes[0]]
    corr = {}
    champs = {c["nom"]: c for c in o["champs"] if not c.get("lecture") and c["type"] != "password"}
    for n, c in champs.items():
        for cand in [sans_accent(c["lib"]), n] + ALIAS.get(n, []):
            if cand in norme and norme.index(cand) not in corr.values():
                corr[n] = norme.index(cand)
                break
    ident = "login" if cle == "utilisateur" else "nom"
    if ident not in corr:
        raise Erreur("Colonne « %s » introuvable. Colonnes lues : %s" % (champs[ident]["lib"], ", ".join(lignes[0])[:300]))
    bilan = dict(colonnes=[champs[n]["lib"] for n in corr], ignorees=[lignes[0][i] for i in range(len(lignes[0])) if i not in corr.values() and lignes[0][i].strip()],
                 crees=0, modifies=0, erreurs=[], simulation=bool(simuler))

    class Annule(Exception):
        pass
    try:
        with tx():
            for num, l in enumerate(lignes[1:], 2):
                if not any(x.strip() for x in l):
                    continue
                d = {}
                try:
                    for n, k in corr.items():
                        v = l[k].strip() if k < len(l) else ""
                        v = v[1:] if v[:2] in ("'=", "'+", "'-", "'@") else v
                        c = champs[n]
                        if c["type"] == "ref" and v:
                            v = _trouver_ou_creer(c["vers"], v)
                        elif c["type"] == "select" and v:
                            v = next((str(a) for a, b in c["options"] if sans_accent(b) == sans_accent(v) or str(a) == v), None)
                        if v not in (None, ""):
                            d[n] = v
                    i = None
                    if o["table"] == "actif" and d.get("serie"):
                        i = val("SELECT id FROM actif WHERE serie=? AND genre=? AND supprime=0", d["serie"], o["genre"])
                    if not i:
                        i = val("SELECT id FROM %s WHERE %s=? COLLATE NOCASE%s" % (
                            o["table"], ident, " AND supprime=0 AND genre='%s'" % o["genre"] if o.get("genre") else ""), d.get(ident) or "")
                        if i and o["table"] == "actif" and d.get("serie") and val("SELECT serie FROM actif WHERE id=?", i):
                            i = None      # même nom, autre numéro de série : autre machine
                    enregistrer(u, cle, d, i)
                    bilan["modifies" if i else "crees"] += 1
                except Erreur as e:
                    bilan["erreurs"].append("Ligne %d : %s" % (num, e))
            if simuler:
                raise Annule
    except Annule:
        pass
    bilan["erreurs_total"] = len(bilan["erreurs"])
    bilan["erreurs"] = bilan["erreurs"][:50]
    if not simuler:
        journal(u, "import CSV", cle, None, "%d créés, %d mis à jour, %d erreurs" % (bilan["crees"], bilan["modifies"], bilan["erreurs_total"]))
    return bilan


def _trouver_ou_creer(vers, v):
    from .core import sans_accent
    o = S.OBJETS[vers]
    if ">" in v and vers in ("lieu", "categorie"):     # « Site > Bâtiment > Salle » (exports GLPI)
        p = None
        for x in [y.strip() for y in v.split(">") if y.strip()]:
            i = val("SELECT id FROM %s WHERE nom=? AND parent_id IS ?" % o["table"], x, p)
            p = i or inserer(o["table"], dict(nom=x, parent_id=p, cree=maintenant(), modifie=maintenant()))
        return p
    i = val("SELECT id FROM %s WHERE sansaccent(%s)=?%s" % (o["table"], titre_sql(vers), " OR sansaccent(login)=?" if vers == "utilisateur" else ""),
            *([sans_accent(v)] * (2 if vers == "utilisateur" else 1)))
    if i:
        return i
    if vers == "utilisateur":
        x = v.split()
        i = val("SELECT id FROM utilisateur WHERE sansaccent(trim(coalesce(nom,'')||' '||coalesce(prenom,'')))=?", sans_accent(v))
        if i:
            return i
        raise Erreur("utilisateur « %s » introuvable (importez d'abord les utilisateurs)" % v) if x else Erreur("utilisateur vide")
    if vers in ("contrat", "budget", "logiciel", "projet", "actif", "sla"):
        raise Erreur("%s « %s » introuvable" % (o["lib"].lower(), v))
    return inserer(o["table"], dict(nom=v, cree=maintenant(), modifie=maintenant()))
