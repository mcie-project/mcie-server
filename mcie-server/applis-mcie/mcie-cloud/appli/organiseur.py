# -*- coding: utf-8 -*-
"""MCIE Cloud : agendas, contacts, tâches et notes."""
import calendar
import datetime as dt
import json
import re
import secrets
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import appli
from mcsocle import registre as S
from mcsocle.core import Erreur, ecrire_date, executer, groupes_de, inserer, lire_date, maintenant, modifier, notifier, param, sans_accent, tous, tx, un
from mcsocle.objets import nom_ref
from mcsocle.server import Brut, route

COULEURS = ["#3987e5", "#2fa36b", "#c98500", "#d9485f", "#8a6de0", "#12a5c4", "#cf5fa6"]
FREQ = {"DAILY": "jour", "WEEKLY": "semaine", "MONTHLY": "mois", "YEARLY": "an"}


# ------------------------------------------------------------------ agendas
def agendas(u):
    if not un("SELECT 1 z FROM agenda WHERE utilisateur_id=?", u["id"]):
        inserer("agenda", dict(utilisateur_id=u["id"], nom="Personnel", couleur=COULEURS[0]))
    g = groupes_de(u["id"])
    r = [dict(a, droit=3) for a in tous("SELECT * FROM agenda WHERE utilisateur_id=? ORDER BY id", u["id"])]
    for a in tous("SELECT a.*,max(p.ecrire) e FROM agenda_partage p JOIN agenda a ON a.id=p.agenda_id WHERE a.utilisateur_id<>? AND (p.utilisateur_id=? OR p.groupe_id IN (%s)) GROUP BY a.id" % ",".join("?" * len(g)), u["id"], u["id"], *g):
        r.append(dict(a, droit=2 if a["e"] else 1, proprietaire=nom_ref("utilisateur", a["utilisateur_id"]), jeton=None))
    return r


def agenda(u, i, mini=1):
    a = next((x for x in agendas(u) if x["id"] == int(i or 0)), None)
    if not a:
        raise Erreur("Agenda introuvable.", 404)
    if a["droit"] < mini:
        raise Erreur("Vous pouvez seulement lire cet agenda.", 403)
    return a


def dates(e, a, b):
    """Débuts des répétitions entre a et b (dates-heures)."""
    d0, f0 = lire_date(e["debut"]), lire_date(e["fin"])
    dur, r, n, k = f0 - d0, e["repetition"], max(1, e["intervalle"] or 1), 0
    fin = lire_date(e["jusque"]) + dt.timedelta(1) if e["jusque"] else None
    exclus = set(json.loads(e["exclus"] or "[]"))
    if r in ("jour", "semaine") and d0 < a - dur:                         # aller directement près de la période
        k = max(0, ((a - dur - d0).days // ((1 if r == "jour" else 7) * n)) - 1)
    while k < 5000:
        if r in ("jour", "semaine"):
            d = d0 + dt.timedelta(k * n * (1 if r == "jour" else 7))
        elif r in ("mois", "an"):
            m = d0.month - 1 + k * n * (1 if r == "mois" else 12)
            y, mo = d0.year + m // 12, m % 12 + 1
            d = d0.replace(year=y, month=mo, day=1) if y <= 9998 else None
            if not d:
                return
            if d0.day > calendar.monthrange(y, mo)[1]:                  # pas de 31 ce mois-là : pas d'événement (comme les autres agendas)
                k += 1
                if d >= b:
                    return
                continue
            d = d.replace(day=d0.day)
        else:
            d = d0
        if d >= b or fin and d >= fin:
            return
        if d + dur > a and d.strftime("%Y-%m-%d") not in exclus:
            yield d, d + dur
        if not r:
            return
        k += 1


@route("GET", "agendas")
def g_agendas(h, u, q, x):
    l = agendas(u)
    for a in l:
        if a["droit"] == 3:
            a["partages"] = [dict(p, nom=nom_ref("utilisateur", p["utilisateur_id"]) or nom_ref("groupe", p["groupe_id"])) for p in tous("SELECT * FROM agenda_partage WHERE agenda_id=?", a["id"])]
    return l


@route("POST", "agendas")
def p_agendas(h, u, q, x):
    a = agenda(u, x["id"], 3) if x.get("id") else None
    if x.get("supprimer"):
        with tx():
            executer("DELETE FROM evenement WHERE agenda_id=?", a["id"])
            executer("DELETE FROM agenda_partage WHERE agenda_id=?", a["id"])
            executer("DELETE FROM agenda WHERE id=?", a["id"])
        return dict(ok=True)
    if x.get("abonnement"):
        j = secrets.token_urlsafe(24) if x["abonnement"] == "creer" else None
        modifier("agenda", a["id"], dict(jeton=j))
        return dict(jeton=j)
    if x.get("partager"):
        uid, gid = int(x.get("utilisateur_id") or 0) or None, int(x.get("groupe_id") or 0) or None
        if bool(uid) == bool(gid) or uid == u["id"]:
            raise Erreur("Choisissez une autre personne ou un groupe.")
        executer("DELETE FROM agenda_partage WHERE agenda_id=? AND utilisateur_id IS ? AND groupe_id IS ?", a["id"], uid, gid)
        inserer("agenda_partage", dict(agenda_id=a["id"], utilisateur_id=uid, groupe_id=gid, ecrire=1 if x.get("ecrire") else 0))
        if uid:
            notifier(uid, "%s partage l'agenda « %s » avec vous" % (nom_ref("utilisateur", u["id"]), a["nom"]), "agenda")
        return dict(ok=True)
    if x.get("departager"):
        executer("DELETE FROM agenda_partage WHERE id=? AND agenda_id=?", int(x["departager"]), a["id"])
        return dict(ok=True)
    n, c = str(x.get("nom") or "").strip()[:80], str(x.get("couleur") or COULEURS[0])
    if not n or not re.fullmatch(r"#[0-9a-fA-F]{6}", c):
        raise Erreur("Donnez un nom à l'agenda.")
    if a:
        modifier("agenda", a["id"], dict(nom=n, couleur=c))
        return dict(id=a["id"])
    return dict(id=inserer("agenda", dict(utilisateur_id=u["id"], nom=n, couleur=c)))


@route("GET", "evenements")
def g_evts(h, u, q, x):
    a, b = lire_date(q["du"]), lire_date(q["au"])
    if not dt.timedelta(0) < b - a < dt.timedelta(400):
        raise Erreur("Période invalide.")
    r = []
    for ag in agendas(u):
        for e in tous("SELECT * FROM evenement WHERE agenda_id=? AND debut<? AND (repetition IS NOT NULL OR fin>?)", ag["id"], ecrire_date(b), ecrire_date(a)):
            for d, f in dates(e, a, b):
                r.append(dict({k: e[k] for k in ("id", "agenda_id", "titre", "lieu", "journee", "repetition")}, debut=ecrire_date(d), fin=ecrire_date(f), couleur=ag["couleur"], droit=ag["droit"]))
    return sorted(r, key=lambda e: (e["debut"], e["titre"]))


@route("GET", r"evenements/(\d+)")
def g_evt(h, u, q, x, i):
    e = un("SELECT * FROM evenement WHERE id=?", int(i))
    if not e:
        raise Erreur("Événement introuvable.", 404)
    return dict(e, droit=agenda(u, e["agenda_id"])["droit"])


@route("POST", "evenements")
def p_evt(h, u, q, x):
    e = un("SELECT * FROM evenement WHERE id=?", int(x["id"])) if x.get("id") else None
    if x.get("id") and not e:
        raise Erreur("Événement introuvable.", 404)
    if e:
        agenda(u, e["agenda_id"], 2)
    if x.get("supprimer"):
        if x.get("date") and e["repetition"]:                       # une seule date d'une série
            l = json.loads(e["exclus"] or "[]") + [ecrire_date(lire_date(x["date"]))[:10]]
            modifier("evenement", e["id"], dict(exclus=json.dumps(sorted(set(l)))))
        else:
            executer("DELETE FROM evenement WHERE id=?", e["id"])
        return dict(ok=True)
    ag = agenda(u, x.get("agenda_id"), 2)
    t = str(x.get("titre") or "").strip()[:200]
    if not t:
        raise Erreur("Donnez un titre à l'événement.")
    j = 1 if x.get("journee") else 0
    a, b = lire_date(x.get("debut")), lire_date(x.get("fin") or x.get("debut"))
    if j:
        a, b = a.replace(hour=0, minute=0, second=0), b.replace(hour=0, minute=0, second=0) + dt.timedelta(1)
    if b <= a:
        if not j and x.get("fin") and b < a:
            raise Erreur("La fin doit être après le début.")
        b = a + dt.timedelta(hours=1)
    r = x.get("repetition") or None
    if r and r not in FREQ.values():
        raise Erreur("Répétition invalide.")
    d = dict(agenda_id=ag["id"], titre=t, lieu=str(x.get("lieu") or "")[:300], description=str(x.get("description") or "")[:10000], debut=ecrire_date(a), fin=ecrire_date(b), journee=j, repetition=r, intervalle=max(1, min(99, int(x.get("intervalle") or 1))), jusque=ecrire_date(lire_date(x["jusque"]))[:10] if r and x.get("jusque") else None,
             rappel=int(x["rappel"]) if str(x.get("rappel") or "").lstrip("-").isdigit() else None, modifie=maintenant())
    if e:
        modifier("evenement", e["id"], dict(d, **({} if e["debut"] == d["debut"] else dict(rappele=None))))
        return dict(id=e["id"])
    return dict(id=inserer("evenement", dict(d, uid=secrets.token_hex(12) + "@mcie-cloud")))


# --- fichiers ICS
def _ech(t):
    return re.sub(r"([\\;,])", r"\\\1", t or "").replace("\r", "").replace("\n", "\\n")


def _plier(l):
    s = []
    for x in l:
        while len(x.encode()) > 73:
            n = 73
            while len(x[:n].encode()) > 73:
                n -= 1
            s.append(x[:n])
            x = " " + x[n:]
        s.append(x)
    return "\r\n".join(s) + "\r\n"


def ics(a):
    z = lambda s, j: ":" + lire_date(s).astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") if not j else ";VALUE=DATE:" + s[:10].replace("-", "")
    l = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//%s//FR" % appli.PRODUIT, "X-WR-CALNAME:" + _ech(a["nom"])]
    inv = {v: k for k, v in FREQ.items()}
    for e in tous("SELECT * FROM evenement WHERE agenda_id=? ORDER BY debut", a["id"]):
        j = e["journee"]
        l += ["BEGIN:VEVENT", "UID:" + e["uid"], "DTSTAMP:" + lire_date(e["modifie"]).astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")]
        # une série garde l'heure locale : elle est écrite avec le fuseau, sinon l'heure change en été
        loc = lambda s: ";TZID=Europe/Paris:" + lire_date(s).strftime("%Y%m%dT%H%M%S") if e["repetition"] and not j else z(s, j)
        l += ["DTSTART" + loc(e["debut"]), "DTEND" + loc(e["fin"]), "SUMMARY:" + _ech(e["titre"])]
        if e["lieu"]:
            l.append("LOCATION:" + _ech(e["lieu"]))
        if e["description"]:
            l.append("DESCRIPTION:" + _ech(e["description"]))
        if e["repetition"]:
            l.append("RRULE:FREQ=%s;INTERVAL=%d%s" % (inv[e["repetition"]], e["intervalle"] or 1, ";UNTIL=" + e["jusque"].replace("-", "") + ("" if j else "T225959Z") if e["jusque"] else ""))
            l += ["EXDATE%s" % (";VALUE=DATE:" + x.replace("-", "") if j else ";TZID=Europe/Paris:" + x.replace("-", "") + "T" + e["debut"][11:].replace(":", "")) for x in json.loads(e["exclus"] or "[]")]
        if e["rappel"] is not None:
            l += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Rappel", "TRIGGER:-PT%dM" % e["rappel"], "END:VALARM"]
        l.append("END:VEVENT")
    return _plier(l + ["END:VCALENDAR"])


def lignes(t):
    """Lignes dépliées : (nom, paramètres, valeur)."""
    for l in re.sub(r"\r?\n[ \t]", "", t.lstrip("\ufeff")).splitlines():
        m = re.match(r'([\w.-]+)((?:;[^=:;]+=(?:"[^"]*"|[^:;]*)|;[^=:;]+)*):(.*)$', l)
        if m:
            p = {k.upper(): v.strip('"') for k, _, v in (z.partition("=") for z in re.findall(r';([^;:"]+(?:"[^"]*")?)', m.group(2)))}
            yield m.group(1).split(".")[-1].upper(), p, m.group(3)


def _des(t):
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) in "nN" else m.group(1), t)


def _date_ics(p, v):
    """(date-heure locale, journée entière)"""
    if p.get("VALUE") == "DATE" or len(v) == 8:
        return dt.datetime.strptime(v[:8], "%Y%m%d"), True
    d = dt.datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
    if v.endswith("Z"):
        return d.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None), False
    if p.get("TZID"):
        try:
            return d.replace(tzinfo=ZoneInfo(p["TZID"])).astimezone().replace(tzinfo=None), False
        except (ZoneInfoNotFoundError, ValueError):
            pass
    return d, False


def importer_ics(ag, texte):
    neufs = maj = simplifies = ignores = 0
    e, pile = None, []
    for n, p, v in lignes(texte):
        if n == "BEGIN":
            pile.append(v.upper())
            if v.upper() == "VEVENT":
                e = {}
            continue
        if n == "END":
            if pile:
                pile.pop()
            if v.upper() != "VEVENT" or e is None:
                continue
            f, e = e, None
            try:
                a, j = _date_ics(*f["DTSTART"])
                if "DTEND" in f:
                    b = _date_ics(*f["DTEND"])[0]
                else:
                    m = re.fullmatch(r"P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", f.get("DURATION", ({}, ""))[1])
                    w = [int(z or 0) for z in m.groups()] if m else [0] * 5
                    b = a + dt.timedelta(weeks=w[0], days=w[1], hours=w[2], minutes=w[3], seconds=w[4])
                if b <= a:
                    b = a + (dt.timedelta(1) if j else dt.timedelta(minutes=30))
            except (KeyError, ValueError):
                ignores += 1
                continue
            if "RECURRENCE-ID" in f:                               # exception d'une série : non gérée
                simplifies += 1
                continue
            r = dict(z.split("=", 1) for z in f.get("RRULE", ({}, ""))[1].upper().split(";") if "=" in z)
            rep, jus = FREQ.get(r.get("FREQ")), None
            inter = int(r["INTERVAL"]) if r.get("INTERVAL", "").isdigit() else 1
            if rep:
                if r.get("UNTIL"):
                    jus = r["UNTIL"][:8]
                    jus = "%s-%s-%s" % (jus[:4], jus[4:6], jus[6:])
                elif r.get("COUNT", "").isdigit():
                    t = dict(debut=ecrire_date(a), fin=ecrire_date(b), repetition=rep, intervalle=inter, jusque=None, exclus="[]")
                    l = []
                    for d, _ in dates(t, a, a + dt.timedelta(36500)):
                        l.append(d)
                        if len(l) >= int(r["COUNT"]):
                            break
                    jus = l[-1].strftime("%Y-%m-%d") if l else None
                if r.get("BYDAY") and not (rep == "semaine" and r["BYDAY"] == ("MO", "TU", "WE", "TH", "FR", "SA", "SU")[a.weekday()]) or r.get("BYSETPOS"):
                    simplifies += 1
            uid = f.get("UID", ({}, ""))[1][:250] or secrets.token_hex(12) + "@import"
            d = dict(agenda_id=ag["id"], uid=uid, titre=_des(f.get("SUMMARY", ({}, "Sans titre"))[1])[:200] or "Sans titre", lieu=_des(f.get("LOCATION", ({}, ""))[1])[:300], description=_des(f.get("DESCRIPTION", ({}, ""))[1])[:10000],
                     debut=ecrire_date(a), fin=ecrire_date(b), journee=1 if j else 0, repetition=rep, intervalle=max(1, inter), jusque=jus, modifie=maintenant(), exclus=json.dumps(sorted({_date_ics(p2, z)[0].strftime("%Y-%m-%d") for p2, v2 in f.get("_EX", []) for z in v2.split(",") if re.match(r"\d{8}", z)})))
            x = un("SELECT id FROM evenement WHERE agenda_id=? AND uid=?", ag["id"], uid)
            if x:
                modifier("evenement", x["id"], d)
                maj += 1
            else:
                inserer("evenement", d)
                neufs += 1
            continue
        if e is not None and pile and pile[-1] == "VEVENT":
            if n == "EXDATE":
                e.setdefault("_EX", []).append((p, v))
            else:
                e.setdefault(n, (p, v))
    return neufs, maj, simplifies, ignores


@route("GET", r"agendas/(\d+)\.ics")
def ics_export(h, u, q, x, i):
    a = agenda(u, i)
    return Brut(ics(a).encode(), "text/calendar; charset=utf-8", re.sub(r"[^\w-]+", "-", sans_accent(a["nom"])) + ".ics")


@route("POST", r"agendas/(\d+)/import")
def ics_import(h, u, q, x, i):
    a = agenda(u, i, 2)
    if "BEGIN:VCALENDAR" not in str(x.get("texte") or ""):
        raise Erreur("Ce fichier n'est pas un agenda au format ICS.")
    with tx():
        n, m, s, g = importer_ics(a, x["texte"])
    return dict(message="%d événement(s) ajouté(s), %d mis à jour.%s%s" % (n, m, " %d répétition(s) complexe(s) simplifiée(s) : vérifiez-les." % s if s else "", " %d ignoré(s)." % g if g else ""))


def abonnement(h, m, q):
    a = un("SELECT a.* FROM agenda a JOIN utilisateur u ON u.id=a.utilisateur_id WHERE a.jeton=? AND u.actif=1", m.group(1))
    if not a:
        return h.envoyer(404, b"Agenda introuvable", "text/plain; charset=utf-8")
    return h.envoyer(200, ics(a).encode(), "text/calendar; charset=utf-8")


S.CHEMINS.append((re.compile(r"^/ics/([\w-]{20,60})\.ics$"), abonnement))


def rappels():
    m, k = dt.datetime.now(), 0
    for e in tous("SELECT e.*,a.utilisateur_id qui FROM evenement e JOIN agenda a ON a.id=e.agenda_id WHERE e.rappel IS NOT NULL"):
        lim = m + dt.timedelta(minutes=e["rappel"])
        for d, _ in dates(e, m, lim + dt.timedelta(seconds=1)):
            c = ecrire_date(d)
            if m <= d <= lim and (e["rappele"] or "") < c:
                executer("UPDATE evenement SET rappele=? WHERE id=?", c, e["id"])
                notifier(e["qui"], "%s : %s" % (d.strftime("%d/%m à %H:%M") if not e["journee"] else d.strftime("%d/%m"), e["titre"]), "agenda?date=" + c[:10], "Rappel : " + e["titre"])
                k += 1
                break
    return "%d envoyé(s)" % k


S.TACHES.append(("Rappels d'agenda", 60, rappels))
S.RECHERCHES.append(lambda u, t: [dict(url="agenda?date=" + e["debut"][:10], nom=e["titre"], type="Événement", plus=e["debut"][:16]) for a in agendas(u) for e in tous("SELECT titre,debut FROM evenement WHERE agenda_id=? AND sansaccent(titre) LIKE ? ORDER BY debut DESC LIMIT 20", a["id"], "%" + sans_accent(t) + "%")][:30] +
                    [dict(url="notes?q=" + t, nom=n["titre"] or n["texte"][:60], type="Note", plus="") for n in tous("SELECT titre,texte FROM note WHERE utilisateur_id=? AND sansaccent(coalesce(titre,'')||' '||coalesce(texte,'')) LIKE ? LIMIT 20", u["id"], "%" + sans_accent(t) + "%")] +
                    [dict(url="o/contact/%d" % c["id"], nom=("%s %s" % (c["prenom"] or "", c["nom"])).strip(), type="Contact", plus=c["mail"] or "") for c in tous("SELECT * FROM contact WHERE utilisateur_id=? AND sansaccent(coalesce(nom,'')||' '||coalesce(prenom,'')||' '||coalesce(societe,'')||' '||coalesce(mail,'')) LIKE ? LIMIT 20", u["id"], "%" + sans_accent(t) + "%")])


# ------------------------------------------------------------------ contacts : chacun ne voit que les siens
S.FILTRES["contact"] = lambda u: (" AND t.utilisateur_id=?", [u["id"]])


def _contact(u, d, donnees, avant, i):
    if not i:
        d["utilisateur_id"] = u["id"]


S.CONTROLES["contact"] = _contact


@route("GET", r"contacts\.vcf")
def vcf(h, u, q, x):
    l = []
    for c in tous("SELECT * FROM contact WHERE utilisateur_id=? ORDER BY nom", u["id"]):
        l += ["BEGIN:VCARD", "VERSION:3.0", "N:%s;%s;;;" % (_ech(c["nom"]), _ech(c["prenom"])), "FN:" + _ech(("%s %s" % (c["prenom"] or "", c["nom"])).strip())]
        for k, n in (("societe", "ORG"), ("fonction", "TITLE"), ("mail", "EMAIL;TYPE=INTERNET"), ("tel", "TEL;TYPE=WORK"), ("mobile", "TEL;TYPE=CELL"), ("anniversaire", "BDAY"), ("commentaire", "NOTE")):
            if c[k]:
                l.append("%s:%s" % (n, _ech(c[k])))
        if c["adresse"]:
            l.append("ADR;TYPE=WORK:;;%s;;;;" % _ech(c["adresse"]))
        l.append("END:VCARD")
    return Brut(_plier(l).encode(), "text/vcard; charset=utf-8", "contacts.vcf")


@route("POST", "contacts/import")
def vcf_import(h, u, q, x):
    c, n, double = None, 0, 0
    if "BEGIN:VCARD" not in str(x.get("texte") or ""):
        raise Erreur("Ce fichier n'est pas une carte de visite vCard (.vcf).")
    with tx():
        for k, p, v in lignes(str(x["texte"])):
            if k == "BEGIN" and v.upper() == "VCARD":
                c = {}
            elif c is None:
                continue
            elif k == "END" and v.upper() == "VCARD":
                nom = c.get("nom") or c.pop("fn", "") or c.get("societe") or c.get("mail")
                c.pop("fn", None)
                if nom:
                    c["nom"] = nom
                    if un("SELECT 1 z FROM contact WHERE utilisateur_id=? AND nom=? AND coalesce(prenom,'')=? AND coalesce(mail,'')=?", u["id"], nom, c.get("prenom") or "", c.get("mail") or ""):
                        double += 1
                    else:
                        inserer("contact", dict(c, utilisateur_id=u["id"], cree=maintenant(), modifie=maintenant()))
                        n += 1
                c = None
            else:
                if p.get("ENCODING", "").upper() == "QUOTED-PRINTABLE" or "QUOTED-PRINTABLE" in p:
                    import quopri
                    v = quopri.decodestring(v.encode()).decode(p.get("CHARSET", "utf-8"), "replace")
                w = [_des(z).strip() for z in re.split(r"(?<!\\);", v)]
                ty = (p.get("TYPE", "") + " " + " ".join(p)).upper()
                if k == "N":
                    c["nom"], c["prenom"] = w[0][:200], (w[1] if len(w) > 1 else "")[:200]
                elif k == "FN":
                    c["fn"] = _des(v)[:200]
                elif k == "ORG":
                    c["societe"] = w[0][:200]
                elif k in ("TITLE", "NOTE"):
                    c["fonction" if k == "TITLE" else "commentaire"] = _des(v)[:5000]
                elif k == "EMAIL":
                    c.setdefault("mail", v.strip()[:200])
                elif k == "TEL":
                    c.setdefault("mobile" if "CELL" in ty else "tel", v.replace("tel:", "").strip()[:60])
                elif k == "ADR":
                    c.setdefault("adresse", ", ".join(z for z in w if z)[:500])
                elif k == "BDAY" and re.match(r"\d{4}-?\d{2}-?\d{2}", v):
                    z = v.replace("-", "")
                    c["anniversaire"] = "%s-%s-%s" % (z[:4], z[4:6], z[6:8])
    return dict(message="%d contact(s) ajouté(s)%s." % (n, ", %d déjà présent(s)" % double if double else ""))


# ------------------------------------------------------------------ tâches et notes
@route("GET", "taches")
def g_taches(h, u, q, x):
    return tous("SELECT * FROM tache WHERE utilisateur_id=? AND (faite IS NULL OR faite>?) ORDER BY faite IS NOT NULL, echeance IS NULL, echeance, priorite DESC, id", u["id"], ecrire_date(dt.datetime.now() - dt.timedelta(30)))


@route("POST", "taches")
def p_taches(h, u, q, x):
    t = un("SELECT * FROM tache WHERE id=? AND utilisateur_id=?", int(x["id"]), u["id"]) if x.get("id") else None
    if x.get("id") and not t:
        raise Erreur("Tâche introuvable.", 404)
    if x.get("supprimer"):
        executer("DELETE FROM tache WHERE id=?", t["id"])
        return dict(ok=True)
    d = {}
    if "faite" in x:
        d["faite"] = maintenant() if x["faite"] else None
    if "titre" in x or not t:
        d["titre"] = str(x.get("titre") or "").strip()[:300]
        if not d["titre"]:
            raise Erreur("Écrivez la tâche.")
    if "echeance" in x:
        d["echeance"] = ecrire_date(lire_date(x["echeance"]))[:10] if x["echeance"] else None
    for k, n in (("liste", 60), ("note", 5000)):
        if k in x:
            d[k] = str(x[k] or "").strip()[:n]
    if "priorite" in x:
        d["priorite"] = 1 if x["priorite"] else 0
    if t:
        modifier("tache", t["id"], d)
        return dict(id=t["id"])
    return dict(id=inserer("tache", dict(d, utilisateur_id=u["id"], cree=maintenant())))


@route("GET", "notes")
def g_notes(h, u, q, x):
    return tous("SELECT * FROM note WHERE utilisateur_id=? AND sansaccent(coalesce(titre,'')||' '||coalesce(texte,'')) LIKE ? ORDER BY epingle DESC, modifie DESC", u["id"], "%" + sans_accent(q.get("q") or "") + "%")


@route("POST", "notes")
def p_notes(h, u, q, x):
    n = un("SELECT * FROM note WHERE id=? AND utilisateur_id=?", int(x["id"]), u["id"]) if x.get("id") else None
    if x.get("id") and not n:
        raise Erreur("Note introuvable.", 404)
    if x.get("supprimer"):
        executer("DELETE FROM note WHERE id=?", n["id"])
        return dict(ok=True)
    d = {k: str(x[k] or "")[:m] for k, m in (("titre", 200), ("texte", 200000)) if k in x}
    if "couleur" in x and (not x["couleur"] or re.fullmatch(r"#[0-9a-f]{6}", x["couleur"])):
        d["couleur"] = x["couleur"]
    if "epingle" in x:
        d["epingle"] = 1 if x["epingle"] else 0
    if not n and not (d.get("titre") or d.get("texte")):
        raise Erreur("La note est vide.")
    if set(d) - {"epingle"}:
        d["modifie"] = maintenant()
    if n:
        modifier("note", n["id"], d)
        return dict(id=n["id"])
    return dict(id=inserer("note", dict(d, utilisateur_id=u["id"])))


@route("GET", "accueil_cloud")
def accueil(h, u, q, x):
    from . import fichiers as F
    m = dt.datetime.now()
    e = g_evts(h, u, dict(du=ecrire_date(m)[:10], au=ecrire_date(m + dt.timedelta(8))[:10]), None)
    return dict(evenements=[z for z in e if z["fin"] > ecrire_date(m)][:8], taches=[t for t in g_taches(h, u, q, x) if not t["faite"]][:8], recents=F.lister(h, u, dict(vue="recents"), None)["fichiers"][:8], recus=F.lister(h, u, dict(vue="recus"), None)["fichiers"][:8], message=param("accueil"))
