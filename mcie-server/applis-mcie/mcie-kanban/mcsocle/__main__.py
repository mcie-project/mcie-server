# -*- coding: utf-8 -*-
"""Socle MCIE : ligne de commande (python3 -m mcsocle …), utilisée par le service et par install.sh."""
import argparse
import getpass
import os
import sys

import appli

from . import core, planifie  # noqa: F401
from .chargement import charger


def mdp_saisi(stdin):
    if stdin:
        return sys.stdin.readline().rstrip("\r\n")
    a = getpass.getpass("Nouveau mot de passe (12 caractères minimum) : ")
    if a != getpass.getpass("Confirmez : "):
        raise core.Erreur("Les mots de passe ne correspondent pas.")
    return a


def main():
    charger()
    ap = argparse.ArgumentParser(prog="mcsocle", description="%s %s" % (appli.PRODUIT, appli.VERSION))
    s = ap.add_subparsers(dest="cmd")
    s.add_parser("serveur", help="lance le serveur web")
    p = s.add_parser("base", help="crée ou met à niveau la base")
    p.add_argument("--organisation")
    p.add_argument("--url", help="adresse du portail, enregistrée seulement si aucune ne l'est déjà")
    p = s.add_parser("motdepasse", help="crée un administrateur, ou change un mot de passe")
    p.add_argument("login", nargs="?", default="admin")
    p.add_argument("--stdin", action="store_true")
    p.add_argument("--existe", action="store_true", help="indique seulement si un administrateur existe (code de sortie)")
    s.add_parser("sauvegarder")
    p = s.add_parser("restaurer")
    p.add_argument("archive")
    s.add_parser("diagnostic")
    s.add_parser("demo", help="ajoute des données d'exemple (base vide uniquement)")
    a = ap.parse_args()
    if a.cmd in (None, "serveur"):
        from .server import lancer
        return lancer()
    if a.cmd == "restaurer":
        core.DATA.mkdir(parents=True, exist_ok=True)
        core.restaurer(a.archive)
        print("Restauration terminée.")
        return
    if a.cmd == "diagnostic":
        from .diagnostic import main as diag
        return diag()
    core.initialiser()
    if a.cmd == "base":
        if a.url and core.param("url"):
            a.url = None
        d = {k: v for k, v in (("organisation", a.organisation), ("url", a.url)) if v}
        if d:
            core.regler(d)
        print("Base prête : %s" % core.BASE)
    elif a.cmd == "motdepasse":
        if a.existe:
            sys.exit(0 if core.val("SELECT 1 FROM utilisateur WHERE profil='admin' AND actif=1") else 1)
        m = mdp_saisi(a.stdin)
        core.controler_mdp(m, a.login)
        u = core.un("SELECT * FROM utilisateur WHERE login=? COLLATE NOCASE", a.login)
        if u and u["source"] == "annuaire":
            raise core.Erreur("Le mot de passe de ce compte est géré par l'annuaire.")
        d = dict(mdp_hash=core.hacher(m), actif=1, doit_changer=0, modifie=core.maintenant())
        if u:
            core.modifier("utilisateur", u["id"], dict(d, totp_actif=0, totp=None))
            core.executer("DELETE FROM session WHERE utilisateur_id=?", u["id"])
        elif a.login == "admin":
            core.inserer("utilisateur", dict(d, login="admin", nom="Administrateur", profil="admin", source="local", cree=core.maintenant()))
        else:
            raise core.Erreur("Utilisateur « %s » introuvable." % a.login)
        core.journal(None, "mot de passe défini en ligne de commande", "utilisateur", None, a.login)
        print("Mot de passe enregistré pour « %s »." % a.login)
    elif a.cmd == "sauvegarder":
        print(core.SAUV / core.sauvegarder())
    elif a.cmd == "demo":
        from appli.demo import remplir
        remplir()
        print("Données d'exemple ajoutées.")


if __name__ == "__main__":
    os.umask(0o027)
    try:
        main()
    except core.Erreur as e:
        sys.exit("Erreur : %s" % e)
