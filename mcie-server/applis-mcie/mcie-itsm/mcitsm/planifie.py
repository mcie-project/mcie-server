# -*- coding: utf-8 -*-
"""MCIE ITSM : tâches automatiques (courriel, délais, clôture, tickets récurrents, sauvegarde quotidienne)."""
import calendar
import datetime as dt
import sys
import threading
import time

from . import core, courriel, itil
from . import schema as S
from .core import ecrire_date, executer, journal, lire_date, maintenant, modifier, param, tous, tx, un, val

ETAT = {}        # nom -> {date, ok, texte}


def _suivante(d, periode):
    if periode == "jour":
        return d + dt.timedelta(1)
    if periode == "semaine":
        return d + dt.timedelta(7)
    n = d.month - 1 + {"mois": 1, "trimestre": 3, "an": 12}.get(periode, 1)
    a, m = d.year + n // 12, n % 12 + 1
    return d.replace(year=a, month=m, day=min(d.day, calendar.monthrange(a, m)[1]))


def recurrents():
    n = 0
    for r in tous("SELECT * FROM recurrent WHERE actif=1 AND prochaine<=?", maintenant()):
        admin = un("SELECT * FROM utilisateur WHERE profil='admin' AND actif=1 ORDER BY id LIMIT 1")
        if not admin:
            break
        with tx():
            p, m = lire_date(r["prochaine"]), dt.datetime.now()
            while p <= m:                       # serveur arrêté longtemps : un seul ticket, pas un par période manquée
                p = _suivante(p, r["periode"])
            modifier("recurrent", r["id"], {"prochaine": ecrire_date(p)})
            itil.creer(admin, "ticket", dict(titre=r["nom"], contenu=r["contenu"], type=r["type"], urgence=r["urgence"], categorie_id=r["categorie_id"], demandeurs=[r["demandeur_id"] or admin["id"]],
                                             attribues=[dict(groupe_id=r["groupe_id"])] * bool(r["groupe_id"]) + [r["technicien_id"]] * bool(r["technicien_id"])), source="recurrent")
            n += 1
    return "%d ticket(s) créé(s)" % n


def delais():
    """Prévient les techniciens avant, puis au dépassement d'un délai."""
    m, n, pct = maintenant(), 0, param("alerte_sla_pct")
    for t in tous("SELECT * FROM itil WHERE genre='ticket' AND supprime=0 AND statut NOT IN ('resolu','clos','attente') AND alerte<2 AND (ttr<>'' OR tto<>'')"):
        niveau = 0
        for k in ("ttr",) + (("tto",) if not t["pris"] else ()):
            if t[k]:
                a, b = lire_date(t["ouvert"]), lire_date(t[k])
                if m >= t[k]:
                    niveau = 2
                elif dt.datetime.now() >= a + (b - a) * (pct / 100.0):
                    niveau = max(niveau, 1)
        if niveau > t["alerte"]:
            with tx():
                modifier("itil", t["id"], {"alerte": niveau})
                itil.notifier(t["id"], "retard" if niveau == 2 else "alerte")
            n += 1
    return "%d alerte(s)" % n


def clotures():
    j, n = param("cloture_auto_jours"), 0
    if j <= 0:
        return "désactivée"
    for t in tous("SELECT id FROM itil WHERE genre='ticket' AND supprime=0 AND statut='resolu' AND resolu<=?", ecrire_date(dt.datetime.now() - dt.timedelta(j))):
        with tx():
            executer("UPDATE itil SET statut='clos', clos=?, modifie=? WHERE id=?", maintenant(), maintenant(), t["id"])
            executer("UPDATE itil_evt SET etat='acceptee', reponse='Sans réponse du demandeur' WHERE itil_id=? AND nature='solution' AND etat='proposee'", t["id"])
            journal(None, "clôture automatique", "ticket", t["id"], "%d jours sans réponse" % j)
            itil.notifier(t["id"], "cloture")
        n += 1
    return "%d ticket(s) clos" % n


def menage():
    executer("DELETE FROM session WHERE vu<?", time.time() - param("session_heures") * 3600)
    executer("DELETE FROM notif WHERE lu=1 AND date<?", ecrire_date(dt.datetime.now() - dt.timedelta(60)))
    executer("DELETE FROM courriel WHERE etat='envoye' AND date<?", ecrire_date(dt.datetime.now() - dt.timedelta(90)))
    return "fait"


def sauvegarde():
    if not param("sauvegarde_auto"):
        return "désactivée"
    jour = dt.date.today().strftime("mcie-itsm-%Y%m%d")
    if any(s["nom"].startswith(jour) for s in core.sauvegardes()):
        return "déjà faite aujourd'hui"
    return core.sauvegarder()


TACHES = [("Envoi des courriels", 30, lambda: "%d envoyé(s)" % courriel.expedier()), ("Relève de la boîte du support", 120, lambda: "%d message(s)" % len(courriel.relever()) if param("imap_actif") else "désactivée"),
          ("Surveillance des délais", 60, delais), ("Tickets récurrents", 60, recurrents), ("Clôture automatique", 1800, clotures), ("Sauvegarde quotidienne", 1800, sauvegarde), ("Ménage", 3600, menage)]


def boucle(arret):
    prochain = {n: time.time() + 5 for n, _, _ in TACHES}
    while not arret.wait(5):
        for n, delai, f in TACHES:
            if time.time() >= prochain[n]:
                prochain[n] = time.time() + delai
                try:
                    ETAT[n] = dict(date=maintenant(), ok=True, texte=f())
                except Exception as e:
                    ETAT[n] = dict(date=maintenant(), ok=False, texte=str(e)[:300])
                    print("Tâche « %s » : %s" % (n, e), file=sys.stderr, flush=True)


def demarrer():
    arret = threading.Event()
    threading.Thread(target=boucle, args=(arret,), daemon=True, name="taches").start()
    return arret
