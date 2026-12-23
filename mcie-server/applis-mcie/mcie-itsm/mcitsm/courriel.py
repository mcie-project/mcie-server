# -*- coding: utf-8 -*-
"""MCIE ITSM : notifications par courriel (SMTP) et tickets créés depuis une boîte (IMAP)."""
import email
import email.policy
import html
import imaplib
import re
import smtplib
import socket
import ssl
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from .core import Erreur, executer, inserer, maintenant, param, tous, un, val

REF = re.compile(r"\[MCIE #(\d+)\]")


def _ctx(verifier):
    c = ssl.create_default_context()
    if not verifier:
        c.check_hostname = False
        c.verify_mode = ssl.CERT_NONE
    return c


def en_file(a, sujet, corps, itil_id=None):
    if param("smtp_actif") and a:
        inserer("courriel", dict(date=maintenant(), a=a, sujet=re.sub(r"[\r\n]+", " ", sujet)[:250], corps=corps, itil_id=itil_id))


def pour_ticket(a, t, phrase, texte, auteur):
    p = param()
    if not p["smtp_actif"]:
        return
    lignes = [phrase + (" par " + auteur if auteur else ""), "", "Ticket n° %d : %s" % (t["id"], t["titre"])]
    if texte:
        lignes += ["", str(texte)]
    elif phrase == "Nouveau ticket" and t["contenu"]:
        lignes += ["", t["contenu"]]
    if p["url"]:
        lignes += ["", "Ouvrir le ticket : %s/#/%s/%d" % (p["url"].rstrip("/"), t["genre"], t["id"])]
    if p["imap_actif"]:
        lignes += ["", "Vous pouvez répondre directement à ce message."]
    lignes += ["", "-- ", "%s, assistance informatique" % p["organisation"]]
    en_file(a, "[MCIE #%d] %s · %s" % (t["id"], phrase, t["titre"]), "\n".join(lignes), t["id"])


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


def _message(p, a, sujet, corps):
    m = EmailMessage(policy=email.policy.SMTP)
    de = p["smtp_de"] or p["smtp_user"]
    m["From"] = "%s <%s>" % (re.sub(r'[<>"\r\n,;:@]', " ", p["organisation"] or "MCIE ITSM"), de)
    m["To"], m["Subject"], m["Date"] = a, sujet, formatdate(localtime=True)
    m["Message-ID"] = make_msgid(domain=de.rpartition("@")[2] or "localhost")
    m["Auto-Submitted"] = "auto-generated"
    m["X-MCIE-ITSM"] = "1"
    m.set_content(corps)
    return m


def tester(a):
    p = param()
    if not a:
        raise Erreur("Votre fiche n'a pas d'adresse e-mail.")
    try:
        with _connexion(p) as s:
            s.send_message(_message(p, a, "Essai d'envoi MCIE ITSM", "L'envoi de courriel de MCIE ITSM fonctionne."))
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
                s.send_message(_message(p, c["a"], c["sujet"], c["corps"]))
                executer("UPDATE courriel SET etat='envoye', erreur=NULL, essais=essais+1 WHERE id=?", c["id"])
                n += 1
            except (OSError, smtplib.SMTPException, ValueError) as e:
                echec(c, e)
                try:
                    s.rset()
                except (OSError, smtplib.SMTPException):
                    break
    return n


# ------------------------------------------------------------------ réception
def _texte(m):
    c = m.get_body(preferencelist=("plain", "html"))
    if c is None:
        return ""
    try:
        t = c.get_content()
    except (LookupError, UnicodeError):
        t = (c.get_payload(decode=True) or b"").decode("utf-8", "replace")
    if c.get_content_type() == "text/html":
        t = re.sub(r"(?is)<(script|style|head).*?</\1>", "", t)
        t = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", t)
        t = html.unescape(re.sub(r"<[^>]+>", "", t))
    return re.sub(r"\n{3,}", "\n\n", t.replace("\r\n", "\n").replace("\xa0", " ")).strip()


def _sans_citation(t):
    r = []
    for l in t.split("\n"):
        if re.match(r"^\s*(Le .{5,120} a écrit\s*:|On .{5,120} wrote:|-{3,}\s*(Message d'origine|Original Message))", l) or (
                re.match(r"^\s*(De|From)\s*:.+@", l) and r):
            break
        if not l.lstrip().startswith(">"):
            r.append(l)
    return "\n".join(r).strip() or t


def traiter_message(brut):
    """Transforme un courriel reçu en ticket ou en suivi. Renvoie une phrase de compte rendu."""
    from . import documents, itil
    m = email.message_from_bytes(brut, policy=email.policy.default)
    if m.get("X-MCIE-ITSM") or (m.get("Auto-Submitted", "no").lower() != "no") or m.get("Precedence", "").lower() in ("bulk", "junk", "list", "auto_reply") or m.get("List-Id"):
        return "ignoré : message automatique"
    de = parseaddr(str(m.get("From", "")))[1].lower()
    p = param()
    if not de or de in (p["smtp_de"].lower(), p["imap_user"].lower()):
        return "ignoré : expéditeur vide ou boîte du support"
    u = un("SELECT * FROM utilisateur WHERE mail=? COLLATE NOCASE AND actif=1", de)
    if not u:
        if not p["imap_inconnus"]:
            return "refusé : expéditeur inconnu (%s)" % de
        login = re.sub(r"[^a-z0-9._@-]", "", de)[:80]
        if val("SELECT 1 FROM utilisateur WHERE login=? COLLATE NOCASE", login) or val("SELECT 1 FROM utilisateur WHERE mail=? COLLATE NOCASE", de):
            return "refusé : compte désactivé (%s)" % de
        i = inserer("utilisateur", dict(login=login, nom=parseaddr(str(m.get("From")))[0][:100] or de, mail=de, profil="demandeur", actif=1, source="courriel", cree=maintenant(), modifie=maintenant()))
        u = un("SELECT * FROM utilisateur WHERE id=?", i)
    # l'adresse d'un expéditeur peut être imitée : par courriel, chacun n'a que les droits d'un demandeur
    u = dict(u, profil="demandeur")
    sujet = re.sub(r"\s+", " ", str(m.get("Subject") or "(sans objet)")).strip()
    texte = _texte(m)
    n, cr = None, ""
    r = REF.search(sujet)
    if r:
        try:
            itil.charger(u, int(r.group(1)))
            n = int(r.group(1))
            t = un("SELECT * FROM itil WHERE id=?", n)
            corps = _sans_citation(texte) or "(message vide)"
            if t["statut"] in ("clos", "resolu"):
                itil.rouvrir(u, n, corps)
            else:
                itil.evenement(u, n, dict(nature="suivi", contenu=corps))
            cr = "suivi ajouté au ticket %d" % n
        except Erreur as e:
            if e.code != 404:
                return "refusé : %s" % e
            n = None
    if n is None:
        n = itil.creer(u, "ticket", dict(titre=REF.sub("", sujet).strip() or "(sans objet)", contenu=texte), source="courriel")
        cr = "ticket %d créé" % n
    for a in list(m.iter_attachments())[:20]:
        c = a.get_payload(decode=True)
        if c:
            try:
                documents.ajouter(u, "itil", n, a.get_filename() or "piece-jointe", c, verifier=False)
            except Erreur:
                pass
    return cr


def relever():
    p = param()
    if not p["imap_actif"]:
        return []
    if not p["imap_hote"] or not p["imap_user"]:
        raise Erreur("Serveur IMAP ou identifiant non renseignés.")
    r = []
    try:
        b = imaplib.IMAP4_SSL(p["imap_hote"], int(p["imap_port"] or 993), ssl_context=_ctx(p["imap_verifier"]), timeout=30)
        try:
            b.login(p["imap_user"], p["imap_mdp"])
            if b.select('"%s"' % (p["imap_dossier"] or "INBOX").replace('"', ""))[0] != "OK":
                raise Erreur("Dossier IMAP introuvable : %s" % p["imap_dossier"])
            for n in b.search(None, "UNSEEN")[1][0].split()[:50]:
                ok, d = b.fetch(n, "(BODY.PEEK[])")
                if ok != "OK" or not d or not isinstance(d[0], tuple):
                    continue
                try:
                    r.append(traiter_message(d[0][1]))
                except Exception as e:                       # un message illisible ne bloque pas les autres
                    r.append("erreur : %s" % e)
                b.store(n, "+FLAGS", "\\Seen")
        finally:
            try:
                b.logout()
            except (OSError, imaplib.IMAP4.error):
                pass
    except (OSError, imaplib.IMAP4.error, socket.timeout) as e:
        raise Erreur("Relève impossible : %s" % e)
    return r
