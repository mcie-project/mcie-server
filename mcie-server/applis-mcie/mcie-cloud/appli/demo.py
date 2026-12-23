# -*- coding: utf-8 -*-
"""MCIE Cloud : données d'exemple (personnes et documents fictifs)."""
import datetime as dt
import io
import secrets

from mcsocle import objets
from mcsocle.core import Erreur, ecrire_date, hacher, inserer, maintenant, modifier, tx, un, val

from . import api, fichiers as F, organiseur as O


def _pdf(t):
    """Petit PDF d'une page écrit à la main."""
    c = ("BT /F1 22 Tf 60 760 Td (%s) Tj ET" % t).encode("latin-1", "replace")
    o = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Resources<</Font<</F1 4 0 R>>>>/Contents 5 0 R>>", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>", b"<</Length %d>>stream\n%s\nendstream" % (len(c), c)]
    r, pos = b"%PDF-1.4\n", []
    for i, x in enumerate(o, 1):
        pos.append(len(r))
        r += b"%d 0 obj%s endobj\n" % (i, x)
    return r + b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % p for p in pos) + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(r)


def _image(a, b):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return b""
    im = Image.linear_gradient("L").resize((1200, 800))
    im = Image.composite(Image.new("RGB", im.size, a), Image.new("RGB", im.size, b), im)
    d = ImageDraw.Draw(im)
    for k in range(6):
        d.rectangle([140 + k * 160, 300 - (k % 3) * 60, 250 + k * 160, 800], fill=tuple(int(x * .45) for x in b))
    s = io.BytesIO()
    im.save(s, "JPEG", quality=85)
    return s.getvalue()


def remplir():
    if val("SELECT count(*) FROM noeud"):
        raise Erreur("L'espace contient déjà des fichiers : les exemples ne sont ajoutés que dans une base vide.")
    adm = un("SELECT * FROM utilisateur WHERE profil='admin' ORDER BY id")
    U = {}
    with tx():
        for lo, p, n in (("l.petit", "Laura", "Petit"), ("k.diallo", "Karim", "Diallo"), ("s.nguyen", "Sophie", "Nguyen")):
            i = objets.enregistrer(adm, "utilisateur", dict(login=lo, prenom=p, nom=n, profil="utilisateur", actif=1, mail=lo + "@martinscie.example"))
            modifier("utilisateur", i, dict(mdp_hash=hacher(secrets.token_urlsafe(20))))
            U[lo] = un("SELECT * FROM utilisateur WHERE id=?", i)
        g = objets.enregistrer(adm, "groupe", dict(nom="Équipe informatique"))
        for x in U.values():
            inserer("membre", dict(groupe_id=g, utilisateur_id=x["id"]))

    def fic(u, parent, nom, contenu):
        t = F.dossier("envois") / secrets.token_hex(12)
        t.write_bytes(contenu if isinstance(contenu, bytes) else contenu.encode())
        return F.ranger(u, parent["proprietaire_id"] if parent else u["id"], parent["id"] if parent else None, nom, t, t.stat().st_size)
    dos = lambda u, p, nom: F.creer_dossier(u, u["id"], p["id"] if p else None, nom)
    doc, photo, proj, ech = dos(adm, None, "Documents"), dos(adm, None, "Photos"), dos(adm, None, "Projet pare-feu"), dos(adm, None, "À transmettre")
    fic(adm, None, "Bienvenue.md", "# Bienvenue dans MCIE Cloud\n\n- Glissez vos fichiers dans cette page pour les envoyer\n- Cliquez sur **Partager** pour travailler à plusieurs\n- Les anciennes versions et la corbeille vous protègent des erreurs\n")
    fic(adm, doc, "Contrat de maintenance.pdf", _pdf("Contrat de maintenance (exemple)"))
    fic(adm, doc, "Facture 2026-114.pdf", _pdf("Facture 2026-114 (exemple)"))
    fic(adm, doc, "Inventaire du parc.csv", "Nom;Type;Emplacement\nPC-ACC-01;Poste;Accueil\nDC01;Serveur;Baie A\n")
    n = fic(adm, proj, "Plan de migration.md", "# Plan de migration\n\nBrouillon.\n")
    fic(adm, proj, "Plan de migration.md", "# Plan de migration\n\n## Samedi\n- 8 h : sauvegarde de la configuration\n- 9 h : bascule du pare-feu\n- 10 h : recette par Sophie\n\n## Retour arrière\n- Rebrancher l'ancien boîtier, durée 10 minutes\n")
    fic(adm, proj, "règles.conf", "# extrait\npass in on lan proto tcp to any port { 80 443 }\nblock in on wan all\n")
    fic(adm, dos(adm, proj, "Schémas"), "adressage.txt", "LAN 192.168.10.0/24\nServeurs 192.168.20.0/24\n")
    for nom, a, b in (("Bureau.jpg", (20, 40, 110), (90, 180, 240)), ("Façade.jpg", (120, 40, 60), (250, 190, 120)), ("Baie informatique.jpg", (10, 60, 60), (120, 230, 190))):
        c = _image(a, b)
        if c:
            fic(adm, photo, nom, c)
    F.agir(None, adm, {}, dict(action="commenter", ids=[n["id"]], texte="Version relue avec Karim, prête pour samedi."))
    F.agir(None, adm, {}, dict(action="etiquettes", ids=[n["id"]], noms=["migration", "important"]))
    F.agir(None, adm, {}, dict(action="favori", ids=[n["id"], doc["id"]], oui=1))
    F.partager(None, adm, {}, dict(groupe_id=g, droits="ecriture"), proj["id"])
    F.partager(None, adm, {}, dict(type="lien", droits="depot"), ech["id"])
    lp = dos(U["l.petit"], None, "Supports de formation")
    fic(U["l.petit"], lp, "Programme.md", "# Formation interne\n\n1. Mots de passe\n2. Sauvegardes\n3. Hameçonnage\n")
    F.partager(None, U["l.petit"], {}, dict(utilisateur_id=adm["id"], droits="lecture"), lp["id"])
    v = fic(adm, doc, "Ancien devis.txt", "Devis périmé")
    F.a_la_corbeille(adm, v)
    ag = O.agendas(adm)[0]
    eq = inserer("agenda", dict(utilisateur_id=adm["id"], nom="Équipe", couleur="#2fa36b"))
    inserer("agenda_partage", dict(agenda_id=eq, groupe_id=g, ecrire=1))
    j = dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    lun = j - dt.timedelta(j.weekday())
    for a, titre, d, deb, dur, rep in ((eq, "Point d'équipe", 0, 9.5, .5, "semaine"), (ag["id"], "Dentiste", 1, 17, .75, None), (eq, "Recette du pare-feu", 3, 14, 2, None), (ag["id"], "Cours BTS SIO", 2, 8.5, 3.5, None), (eq, "Astreinte Karim", 4, 0, 24, None), (ag["id"], "Renouveler le certificat", 9, 10, .5, None), (ag["id"], "Déjeuner fournisseur", 3, 12, 1.5, None)):
        x = lun + dt.timedelta(d, hours=deb)
        e = O.p_evt(None, adm, {}, dict(agenda_id=a, titre=titre, debut=ecrire_date(x), fin=ecrire_date(x + dt.timedelta(hours=dur if dur < 24 else 0)), journee=dur >= 24, repetition=rep, rappel=15))
        executer_passe(e["id"])
    for t, li, ec, pr in (("Vérifier la sauvegarde du NAS", "Travail", 0, 1), ("Commander des câbles", "Travail", 2, 0), ("Relire le support de cours", "Cours", 4, 0), ("Prendre rendez-vous au garage", "Maison", None, 0)):
        O.p_taches(None, adm, {}, dict(titre=t, liste=li, priorite=pr, echeance=ecrire_date(j + dt.timedelta(ec)) if ec is not None else None))
    for t, x, c in (("Codes de la salle serveur", "Voir le coffre de mots de passe, pas ici !", "#5a1f33"), ("Idées", "- Tableau de bord dans l'entrée\n- Affichage de la supervision\n- **Atelier** sauvegarde", "#123a5c"), ("Câblage", "Baie A : prises 1 à 24\nBaie B : prises 25 à 48", "#17472f")):
        O.p_notes(None, adm, {}, dict(titre=t, texte=x, couleur=c))
    for no, p, so, f, ml, te in (("Durand", "Paul", "Réseaux Plus", "Commercial", "p.durand@reseaux.example", "01 99 00 12 34"), ("Leroy", "Amina", "Mairie", "Responsable informatique", "a.leroy@mairie.example", "01 99 00 45 67"), ("Garcia", "Marc", "Garcia Conseil", "Consultant", "marc@garcia.example", "06 39 98 11 22")):
        inserer("contact", dict(nom=no, prenom=p, societe=so, fonction=f, mail=ml, tel=te, utilisateur_id=adm["id"], cree=maintenant(), modifie=maintenant()))
    _ = api


def executer_passe(i):
    """Pas de rappel rétroactif pour les exemples."""
    modifier("evenement", i, dict(rappele=maintenant()))
