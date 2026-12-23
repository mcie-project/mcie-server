# -*- coding: utf-8 -*-
"""Socle MCIE : tâches automatiques (courriel, sauvegarde quotidienne, et tâches propres à l'application)."""
import datetime as dt
import sys
import threading
import time

import appli

from . import core, courriel
from . import registre as S
from .core import ecrire_date, executer, maintenant, param

ETAT = {}        # nom -> {date, ok, texte}


def menage():
    executer("DELETE FROM session WHERE vu<?", time.time() - param("session_heures") * 3600)
    executer("DELETE FROM notif WHERE lu=1 AND date<?", ecrire_date(dt.datetime.now() - dt.timedelta(60)))
    executer("DELETE FROM courriel WHERE etat='envoye' AND date<?", ecrire_date(dt.datetime.now() - dt.timedelta(90)))
    return "fait"


def sauvegarde():
    if not param("sauvegarde_auto"):
        return "désactivée"
    jour = dt.date.today().strftime(appli.SLUG + "-%Y%m%d")
    if any(s["nom"].startswith(jour) for s in core.sauvegardes()):
        return "déjà faite aujourd'hui"
    return core.sauvegarder()


TACHES = [("Envoi des courriels", 30, lambda: "%d envoyé(s)" % courriel.expedier()), ("Sauvegarde quotidienne", 1800, sauvegarde), ("Ménage", 3600, menage)]


def boucle(arret):
    prochain = {n: time.time() + 5 for n, _, _ in TACHES + S.TACHES}
    while not arret.wait(1):
        for n, delai, f in TACHES + S.TACHES:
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
