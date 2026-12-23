# -*- coding: utf-8 -*-
"""Socle MCIE : envoi de courriels (SMTP), avec file d'attente et nouveaux essais."""
import email.policy
import re
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

import appli

from .core import Erreur, executer, inserer, maintenant, param, tous


def _ctx(verifier):
    c = ssl.create_default_context()
    if not verifier:
        c.check_hostname = False
        c.verify_mode = ssl.CERT_NONE
    return c


def en_file(a, sujet, corps, piece=None):
    """piece : texte d'une invitation d'agenda (ICS), facultatif."""
    if param("smtp_actif") and a:
        inserer("courriel", dict(date=maintenant(), a=a, sujet=re.sub(r"[\r\n]+", " ", sujet)[:250], corps=corps, piece=piece))


def _connexion(p):
    h, port = p["smtp_hote"], int(p["smtp_port"] or 25)
    if not h or not (p["smtp_de"] or p["smtp_user"]):
        raise Erreur("Serveur SMTP ou adresse d'expédition non renseignés.")
    if p["smtp_securite"] == "ssl":
        s = smtplib.SMTP_SSL(h, port, timeout=20, context=_ctx(p["smtp_verifier"]))
    else:
        s = smtplib.SMTP(h, port, timeout=20)
        if p["smtp_securite"] == "starttls":
            s.starttls(context=_ctx(p["smtp_verifier"]))
    if p["smtp_user"]:
        s.login(p["smtp_user"], p["smtp_mdp"])
    return s


def _message(p, a, sujet, corps, piece=None):
    m = EmailMessage(policy=email.policy.SMTP)
    de = p["smtp_de"] or p["smtp_user"]
    m["From"] = "%s <%s>" % (re.sub(r'[<>"\r\n,;:@]', " ", p["organisation"] or appli.PRODUIT), de)
    m["To"], m["Subject"], m["Date"] = a, sujet, formatdate(localtime=True)
    m["Message-ID"] = make_msgid(domain=de.rpartition("@")[2] or "localhost")
    m["Auto-Submitted"] = "auto-generated"
    m["X-MCIE"] = appli.SLUG
    m.set_content(corps)
    if piece:
        m.add_attachment(piece.encode("utf-8"), maintype="text", subtype="calendar", filename="invitation.ics")
    return m


def tester(a):
    p = param()
    if not a:
        raise Erreur("Votre fiche n'a pas d'adresse e-mail.")
    try:
        with _connexion(p) as s:
            s.send_message(_message(p, a, "Essai d'envoi " + appli.PRODUIT, "L'envoi de courriel fonctionne."))
    except (OSError, smtplib.SMTPException, ssl.SSLError) as e:
        raise Erreur("Échec de l'envoi : %s" % e)


def expedier():
    """Envoie les messages en attente ; nouvel essai espacé en cas d'échec (6 essais)."""
    p = param()
    if not p["smtp_actif"]:
        return 0
    file = tous("SELECT * FROM courriel WHERE etat='attente' AND prochain<=? ORDER BY id LIMIT 50", time.time())
    if not file:
        return 0

    def echec(c, e):
        n = c["essais"] + 1
        executer("UPDATE courriel SET essais=?, prochain=?, etat=?, erreur=? WHERE id=?", n, time.time() + 60 * 3 ** n, "erreur" if n >= 6 else "attente", str(e)[:500], c["id"])
    try:
        s = _connexion(p)
    except (OSError, smtplib.SMTPException, Erreur) as e:
        for c in file:
            echec(c, e)
        return 0
    n = 0
    with s:
        for c in file:
            try:
                s.send_message(_message(p, c["a"], c["sujet"], c["corps"], c["piece"]))
                executer("UPDATE courriel SET etat='envoye', erreur=NULL, essais=essais+1 WHERE id=?", c["id"])
                n += 1
            except (OSError, smtplib.SMTPException, ValueError) as e:
                echec(c, e)
                try:
                    s.rset()
                except (OSError, smtplib.SMTPException):
                    break
    return n
