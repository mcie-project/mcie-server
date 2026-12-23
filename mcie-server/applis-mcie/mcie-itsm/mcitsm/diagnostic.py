# -*- coding: utf-8 -*-
"""MCIE ITSM : diagnostic en console (sudo mcie-itsm-diagnostic)."""
import datetime as dt
import shutil
import socket
import subprocess

from . import PRODUIT, VERSION, annuaire, core


def main():
    ok, ko, info = "  \033[32m✔\033[0m ", "  \033[31m✖\033[0m ", "  · "
    print("%s %s : diagnostic" % (PRODUIT, VERSION))
    c = core.conf()
    e = subprocess.run(["systemctl", "is-active", "mcie-itsm"], capture_output=True, text=True).stdout.strip() if shutil.which("systemctl") else "?"
    print((ok if e == "active" else ko) + "service mcie-itsm : %s" % e)
    try:
        socket.create_connection(("127.0.0.1", int(c["port"])), 3).close()
        print(ok + "port %s/TCP à l'écoute (%s)" % (c["port"], "HTTPS" if c["https"] else "HTTP"))
    except OSError as x:
        print(ko + "port %s/TCP : %s" % (c["port"], x))
    if c["https"]:
        r = subprocess.run(["openssl", "x509", "-in", c["cert"], "-noout", "-enddate", "-ext", "subjectAltName"], capture_output=True, text=True)
        print((ok if r.returncode == 0 else ko) + "certificat : " + (" ".join(r.stdout.split()) or r.stderr.strip())[:200])
    try:
        core.initialiser()
        r = core.val("PRAGMA integrity_check")
        print((ok if r == "ok" else ko) + "base : %s (%.1f Mo)" % (r, core.BASE.stat().st_size / 1048576))
    except Exception as x:
        print(ko + "base : %s" % x)
        return
    d = shutil.disk_usage(str(core.DATA))
    print((ok if d.free > 1 << 30 else ko) + "disque : %.1f Go libres" % (d.free / 1073741824))
    s = core.sauvegardes()
    print((ok if s else ko) + "dernière sauvegarde : %s" % (s[0]["date"] if s else "aucune"))
    p = core.param()
    if p["ldap_actif"]:
        try:
            print(ok + "annuaire : %d compte(s) lisibles" % len(annuaire.chercher(p)))
        except core.Erreur as x:
            print(ko + str(x))
    n = core.val("SELECT count(*) FROM courriel WHERE etat='erreur'")
    print((ko if n else info) + "courriel : %s, %d envoi(s) en échec" % ("activé" if p["smtp_actif"] else "non activé", n))
    v = core.ecrire_date(dt.datetime.now() - dt.timedelta(7))
    print(info + "agents d'inventaire : %d, dont %d vus depuis 7 jours" % (core.val("SELECT count(*) FROM agent"), core.val("SELECT count(*) FROM agent WHERE contact>=?", v)))
