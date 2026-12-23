# -*- coding: utf-8 -*-
"""Socle MCIE : listes, fiches, exports et imports de tous les objets décrits dans le registre."""
import csv
import io
import re

from . import registre as S
from .core import Erreur, controler_mdp, ecrire_date, executer, hacher, inserer, journal, lire_date, maintenant, modifier, tous, tx, un, val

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
    f = S.FILTRES.get(o["cle"])
    return f(u) if f else ("", [])


def lister(u, cle, q):
    o = objet(cle)
    exiger(u, o)
    champs = [c for c in o["champs"] if c["type"] != "password" and not (c.get("secret_lecture") and not peut(u, o, True))]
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
    cols += ["t.cree", "t.modifie"]
    ou, args = "1=1", []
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
    if cle in S.ENRICHIR:
        S.ENRICHIR[cle](u, lignes)
    return {"total": total, "page": page, "taille": taille, "lignes": lignes}


def lire(u, cle, i):
    o = objet(cle)
    exiger(u, o)
    fs, fa = _filtre_perso(u, o)
    d = un("SELECT t.* FROM %s t WHERE t.id=?%s" % (o["table"], fs), i, *fa)
    if not d:
        raise Erreur("%s introuvable." % o["lib"], 404)
    for k in ("mdp_hash", "totp", "prefs", "dn"):
        d.pop(k, None)
    for c in o["champs"]:
        if c["type"] == "ref":
            d[c["nom"] + "_lib"] = nom_ref(c["vers"], d.get(c["nom"]))
        if c.get("secret_lecture") and not peut(u, o, True) and d.get(c["nom"]):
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
    if i and d.get("parent_id"):
        p, vus = d["parent_id"], set()
        while p and p not in vus:
            if p == i:
                raise Erreur("Boucle dans l'arborescence.")
            vus.add(p)
            p = val("SELECT parent_id FROM %s WHERE id=?" % o["table"], p)
    if cle == "utilisateur":
        _controle_utilisateur(u, d, donnees, avant, i)
    if cle in S.CONTROLES:
        S.CONTROLES[cle](u, d, donnees, avant, i)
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
        if cle in S.APRES:
            S.APRES[cle](u, i, d, avant)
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


# tables où un objet peut être utilisé : (table, colonne)
def _usages(cle):
    o, r = S.OBJETS[cle], []
    for p in S.OBJETS.values():
        for c in p["champs"]:
            if c["type"] == "ref" and S.OBJETS[c["vers"]]["table"] == o["table"]:
                r.append((p["table"], c["nom"], p["libs"]))
    r += [(t, c, l) for v, t, c, l in S.USAGES if v == o["table"]]
    vus, s = set(), []
    for t, c, l in r:
        if (t, c) not in vus:
            vus.add((t, c))
            s.append((t, c, l))
    return s


def supprimer(u, cle, i):
    o = objet(cle)
    exiger(u, o, True)
    nom = lire(u, cle, i)["_titre"]
    if cle == "utilisateur" and i == u["id"]:
        raise Erreur("Vous ne pouvez pas supprimer votre propre compte.")
    if cle == "utilisateur" and val("SELECT profil FROM utilisateur WHERE id=?", i) == "admin" and not val("SELECT 1 FROM utilisateur WHERE profil='admin' AND actif=1 AND id<>?", i):
        raise Erreur("Il doit rester au moins un administrateur actif.")
    with tx():
        auto = " ".join(S.CASCADE.get(cle, []))
        pris = [(l, n) for t, c, l in _usages(cle) if not re.search(r"\b%s\b[^;]*\b%s=\?1" % (t, c), auto) for n in [val("SELECT count(*) FROM %s WHERE %s=?" % (t, c), i)] if n]
        if pris:
            conseil = " Désactivez plutôt le compte." if cle == "utilisateur" else ""
            raise Erreur("« %s » est encore utilisé (%s).%s" % (nom, ", ".join("%s : %d" % x for x in pris[:5]), conseil))
        for r in S.CASCADE.get(cle, []):
            executer(r, i)
        from .documents import supprimer_tout
        supprimer_tout(cle, i)
        executer("DELETE FROM %s WHERE id=?" % o["table"], i)
        if o.get("journal"):
            journal(u, "suppression", cle, i, nom)
    return "« %s » supprimé." % nom


def choix(u, cle, q):
    """Liste courte pour les champs de sélection."""
    from .core import sans_accent
    o = objet(cle)
    if not peut(u, o) and not o.get("choix_tous") and cle not in ("utilisateur", "groupe"):
        raise Erreur("Accès refusé.", 403)
    t = titre_sql(cle)
    ou, a = "1=1", []
    if cle in S.FILTRES:
        f, a = S.FILTRES[cle](u)
        ou += f
        a = list(a)
    if cle in S.CHOIX:
        f, b = S.CHOIX[cle](u, q)
        ou += f
        a = a + list(b)
    if cle == "utilisateur":
        ou += " AND actif=1"
        if q.get("filtre") == "equipe":
            ou += " AND profil IN (%s)" % ",".join("'%s'" % x for x in S.EQUIPE)
        elif q.get("filtre") in S.PROFILS:
            ou += " AND profil=?"
            a.append(q["filtre"])
    for c in o["champs"]:                       # restriction transmise par un autre champ : ?f_projet_id=3
        if q.get("f_" + c["nom"]):
            ou += " AND t.%s=?" % c["nom"]
            a.append(q["f_" + c["nom"]])
    for m in (q.get("q") or "").split()[:5]:
        x = "%" + sans_accent(m) + "%"
        ou += " AND (sansaccent(%s) LIKE ?%s)" % (t, " OR login LIKE ?" if cle == "utilisateur" else "")
        a += [x] * (2 if cle == "utilisateur" else 1)
    sup = o.get("choix_plus", "login" if cle == "utilisateur" else "''")
    return tous("SELECT t.id, %s AS nom, %s AS plus FROM %s t WHERE %s ORDER BY sansaccent(%s) LIMIT 60" % (t, sup, o["table"], ou, t), *a)


# ------------------------------------------------------------------ CSV
def _cellule(v):
    """Neutralise les formules (Excel exécute une cellule qui commence par = + - @)."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "@", "\t", "\r") or (s[:1] == "-" and not re.fullmatch(r"-[\d.,]+", s)) else s


def exporter(u, cle, q):
    o = objet(cle)
    r = lister(u, cle, dict(q, taille=100000, page=1, _export=1))
    champs = [c for c in o["champs"] if c["type"] != "password" and not (c.get("secret_lecture") and not peut(u, o, True))]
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


ALIAS = {   # intitulés courants dans les exports d'autres logiciels
    "nom": ["name", "nom"], "login": ["identifiant", "login", "username", "utilisateur"], "prenom": ["prenom", "first name", "firstname"],
    "mail": ["adresse de messagerie", "e-mail", "email", "courriel", "mail"], "telephone": ["telephone", "phone"], "profil": ["profil", "profile", "role"],
}


def importer(u, cle, texte, simuler=True):
    """Import CSV (Excel ou export d'une application). Les listes manquantes sont créées ; les doublons sont mis à jour."""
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
    ident = o.get("ident") or ("login" if cle == "utilisateur" else "nom")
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
                    i = val("SELECT id FROM %s WHERE %s=? COLLATE NOCASE" % (o["table"], ident), d.get(ident) or "")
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
    if not o.get("creable"):
        raise Erreur("%s « %s » introuvable" % (o["lib"].lower(), v))
    return inserer(o["table"], dict(nom=v, cree=maintenant(), modifie=maintenant()))
