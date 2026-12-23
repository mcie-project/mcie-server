# -*- coding: utf-8 -*-
"""Socle MCIE : comptes d'un annuaire LDAP (Synology LDAP Server, OpenLDAP) ou Active Directory, avec ldap-utils."""
import base64
import os
import re
import subprocess
import tempfile

from . import registre as S
from .core import Erreur, inserer, journal, maintenant, modifier, param, tous, tx, un, val

MODELES = {
    "synology": dict(ldap_login="uid", ldap_nom="sn", ldap_prenom="givenName", ldap_mail="mail", ldap_filtre="(objectClass=person)"),
    "openldap": dict(ldap_login="uid", ldap_nom="sn", ldap_prenom="givenName", ldap_mail="mail", ldap_filtre="(objectClass=inetOrgPerson)"),
    "ad": dict(ldap_login="sAMAccountName", ldap_nom="sn", ldap_prenom="givenName", ldap_mail="mail",
               ldap_filtre="(&(objectCategory=person)(objectClass=user)(!(userAccountControl:1.2.840.113556.1.4.803:=2)))"),
}


def echapper(s):
    return re.sub(r"[\\*()\x00/]", lambda m: "\\%02x" % ord(m.group()), s)


def _lancer(p, cmd, dn, mdp, *args, delai=20):
    if not p["ldap_uri"]:
        raise Erreur("Adresse de l'annuaire non renseignée.")
    env = dict(os.environ, LDAPTLS_REQCERT="demand" if p["ldap_verifier"] else "never", LDAPNOINIT="" if p["ldap_verifier"] else "1")
    if not env["LDAPNOINIT"]:
        env.pop("LDAPNOINIT")
    a = [cmd, "-x", "-H", p["ldap_uri"], "-o", "nettimeout=8"] + (["-ZZ"] if p["ldap_starttls"] else [])
    fd, f = tempfile.mkstemp()               # le mot de passe ne passe jamais par la ligne de commande
    try:
        os.write(fd, (mdp or "").encode())
        os.close(fd)
        if dn:
            a += ["-D", dn, "-y", f]
        r = subprocess.run(a + list(args), capture_output=True, timeout=delai, env=env)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace").strip()
    except FileNotFoundError:
        raise Erreur("Le paquet ldap-utils n'est pas installé (sudo apt install ldap-utils).")
    except subprocess.TimeoutExpired:
        raise Erreur("L'annuaire ne répond pas.")
    finally:
        os.unlink(f)


def _ldif(t):
    r, e = [], None
    for l in t.split("\n"):
        if l.startswith("dn:"):
            e = {"dn": base64.b64decode(l[4:]).decode("utf-8", "replace") if l.startswith("dn::") else l[4:]}
            r.append(e)
        elif not l.strip():
            e = None
        elif e is not None and ":" in l and not l.startswith("#"):
            k, _, v = l.partition(":")
            v = base64.b64decode(v[2:]).decode("utf-8", "replace") if v.startswith(":") else v[1:]
            e.setdefault(k.lower(), v)
    return r


def chercher(p, login=None):
    f = p["ldap_filtre"] or "(objectClass=*)"
    f = f if f.startswith("(") else "(%s)" % f
    if login:
        e = echapper(login)
        f = "(&%s(|(%s=%s)(%s=%s)))" % (f, p["ldap_login"], e, p["ldap_mail"], e)
    at = [p["ldap_login"], p["ldap_nom"], p["ldap_prenom"], p["ldap_mail"], "cn"]
    code, out, err = _lancer(p, "ldapsearch", p["ldap_dn"], p["ldap_mdp"], "-LLL", "-o", "ldif-wrap=no", "-E", "pr=500/noprompt", "-b", p["ldap_base"], f, *at, delai=60)
    if code not in (0, 4):
        raise Erreur("Annuaire : %s" % (err.splitlines()[0] if err else "erreur %d" % code))
    r = []
    for e in _ldif(out):
        lo = e.get(p["ldap_login"].lower())
        if lo:
            r.append(dict(dn=e["dn"], login=lo[:80], nom=(e.get(p["ldap_nom"].lower()) or e.get("cn") or lo)[:200], prenom=(e.get(p["ldap_prenom"].lower()) or "")[:200],
                          mail=(e.get(p["ldap_mail"].lower()) or "").strip()[:200] or None))
    return r


def _fiche(p, e):
    """Crée ou met à jour le compte local correspondant (le profil choisi dans l'application est conservé)."""
    u = un("SELECT * FROM utilisateur WHERE login=? COLLATE NOCASE", e["login"])
    d = dict(nom=e["nom"], prenom=e["prenom"], mail=e["mail"], dn=e["dn"], modifie=maintenant())
    if u:
        if u["source"] != "annuaire":
            return u, False                  # un compte local de même nom n'est jamais repris par l'annuaire
        modifier("utilisateur", u["id"], d)
        return un("SELECT * FROM utilisateur WHERE id=?", u["id"]), False
    i = inserer("utilisateur", dict(d, login=e["login"], profil=p["ldap_profil"] if p["ldap_profil"] in S.PROFILS and p["ldap_profil"] != "admin" else S.PROFIL_DEFAUT, actif=1, source="annuaire", cree=maintenant()))
    return un("SELECT * FROM utilisateur WHERE id=?", i), True


def authentifier(login, mdp):
    """Renvoie la fiche de l'utilisateur si l'annuaire accepte son mot de passe, sinon None."""
    p = param()
    if not p["ldap_actif"] or not mdp:       # un mot de passe vide serait accepté en « connexion anonyme » par certains annuaires
        return None
    l = chercher(p, login)
    if len(l) != 1:
        return None
    code, _, err = _lancer(p, "ldapwhoami", l[0]["dn"], mdp)
    if code == 49:
        return None
    if code != 0:
        raise Erreur("Annuaire : %s" % (err.splitlines()[0] if err else code))
    u, neuf = _fiche(p, l[0])
    if u["source"] != "annuaire":
        return None
    if neuf:
        journal(None, "création depuis l'annuaire", "utilisateur", u["id"], u["login"])
    return u if u["actif"] else None


def synchroniser(u):
    p = param()
    l = chercher(p)
    c = m = i = 0
    with tx():
        for e in l:
            x, neuf = _fiche(p, e)
            if neuf:
                c += 1
            elif x["source"] == "annuaire":
                m += 1
            else:
                i += 1
        vus = {e["login"].lower() for e in l}
        absents = [x["login"] for x in tous("SELECT login FROM utilisateur WHERE source='annuaire' AND actif=1") if x["login"].lower() not in vus]
    journal(u, "synchronisation de l'annuaire", "utilisateur", None, "%d créés, %d mis à jour" % (c, m))
    return dict(trouves=len(l), crees=c, modifies=m, ignores=i, absents=absents[:100], total=val("SELECT count(*) FROM utilisateur WHERE source='annuaire'"))
