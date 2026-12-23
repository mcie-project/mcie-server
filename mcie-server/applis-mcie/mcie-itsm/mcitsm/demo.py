# -*- coding: utf-8 -*-
"""MCIE ITSM : données d'exemple (organisation fictive), pour découvrir l'application ou en TP."""
import datetime as dt
import random
import secrets

from . import itil, objets
from .core import Erreur, ecrire_date, executer, hacher, inserer, lire_date, maintenant, modifier, param, regler, tx, un, val


def remplir():
    if val("SELECT count(*) FROM itil") or val("SELECT count(*) FROM actif"):
        raise Erreur("La base contient déjà des données : les exemples ne sont ajoutés que dans une base vide.")
    admin = un("SELECT * FROM utilisateur WHERE profil='admin' ORDER BY id")
    if not admin:
        raise Erreur("Créez d'abord l'administrateur.")
    h = random.Random(2026)
    smtp = param("smtp_actif")
    regler({"smtp_actif": 0})
    auj = dt.date.today()

    def jour(n):
        return (auj + dt.timedelta(n)).isoformat()

    def cree(cle, **k):
        return objets.enregistrer(admin, cle, k)

    def ref(table, nom):
        return val("SELECT id FROM %s WHERE nom=?" % table, nom)
    with tx():
        lieux = {n: cree("lieu", nom=n, batiment="Siège") for n in ("Accueil", "Bureau comptabilité", "Open space", "Salle serveurs", "Salle de réunion Atlas", "Atelier")}
        gens = {}
        # comptes d'exemple sans mot de passe utilisable : à définir par l'administrateur (Administration › Utilisateurs)
        for lo, pr, no, prof, fct, li in (
                ("c.moreau", "Claire", "Moreau", "superviseur", "Responsable informatique", "Open space"), ("k.diallo", "Karim", "Diallo", "technicien", "Technicien support", "Open space"),
                ("l.petit", "Laura", "Petit", "technicien", "Administratrice réseau", "Salle serveurs"), ("n.roche", "Nicolas", "Roche", "demandeur", "Comptable", "Bureau comptabilité"),
                ("s.garnier", "Sophie", "Garnier", "demandeur", "Assistante de direction", "Accueil"), ("p.leroux", "Paul", "Leroux", "demandeur", "Chef d'atelier", "Atelier"),
                ("i.benali", "Inès", "Benali", "demandeur", "Commerciale", "Open space"), ("t.marchand", "Théo", "Marchand", "demandeur", "Graphiste", "Open space")):
            i = cree("utilisateur", login=lo, prenom=pr, nom=no, profil=prof, fonction=fct, lieu_id=lieux[li], mail="%s@martinscie.example" % lo, actif=1)
            modifier("utilisateur", i, dict(mdp_hash=hacher(secrets.token_urlsafe(24))))
            gens[lo] = un("SELECT * FROM utilisateur WHERE id=?", i)
        sup = ref("groupe", "Support informatique")
        res = cree("groupe", nom="Réseau et systèmes", assignable=1, responsable_id=gens["l.petit"]["id"])
        for g, l in ((sup, "k.diallo"), (sup, "c.moreau"), (res, "l.petit")):
            executer("INSERT INTO membre VALUES(?,?)", g, gens[l]["id"])
        for c, g in (("Matériel", sup), ("Logiciel", sup), ("Impression", sup), ("Comptes et accès", sup), ("Réseau et Internet", res), ("Serveurs et sauvegardes", res), ("Messagerie", res)):
            modifier("categorie", ref("categorie", c), {"groupe_id": g})
        fab = {n: cree("fabricant", nom=n) for n in ("Fabricant A", "Fabricant B", "Fabricant C", "Éditeur bureautique", "Éditeur sécurité")}
        four = cree("fournisseur", nom="Fournitures Pro (exemple)", type="Matériel", telephone="01 00 00 00 00", mail="contact@fournisseur.example")
        ope = cree("fournisseur", nom="Opérateur Fibre (exemple)", type="Opérateur", mail="pro@operateur.example")
        cree("contact", nom="Durand", prenom="Alice", fonction="Chargée de clientèle", fournisseur_id=four, telephone="01 00 00 00 01")
        bud = cree("budget", nom="Informatique %d" % auj.year, debut="%d-01-01" % auj.year, fin="%d-12-31" % auj.year, montant=45000)
        ct = cree("contrat", nom="Maintenance serveurs", numero="MNT-014", type="Maintenance", fournisseur_id=four, debut=jour(-320), fin=jour(45), cout=2400, periodicite="Annuelle", budget_id=bud)
        cree("contrat", nom="Accès Internet fibre", numero="FTTO-88", type="Télécom / Internet", fournisseur_id=ope, debut=jour(-500), fin=jour(230), cout=3600, periodicite="Annuelle", tacite=1, budget_id=bud)
        serv = ref("statut_actif", "En service")
        pc = []
        for n, (nom, ty, qui, li) in enumerate((("PC-COMPTA-01", "Bureau", "n.roche", "Bureau comptabilité"), ("PC-ACCUEIL-01", "Bureau", "s.garnier", "Accueil"), ("PORT-COM-01", "Portable", "i.benali", "Open space"),
                                                ("PORT-SUP-01", "Portable", "k.diallo", "Open space"), ("STA-GRAPH-01", "Station de travail", "t.marchand", "Open space"), ("PC-ATELIER-01", "Bureau", "p.leroux", "Atelier"))):
            pc.append(cree("ordinateur", nom=nom, type_id=ref("type_actif", ty), statut_id=serv, fabricant_id=fab["Fabricant A"], modele="Modèle %d" % (400 + n * 10), serie="EX%05d" % (31000 + n * 7), inventaire="INV-%04d" % (n + 1),
                           utilisateur_id=gens[qui]["id"], lieu_id=lieux[li], ip="192.168.20.%d" % (20 + n), os="Windows 11 Professionnel", ram_mo=16384, disque_go=512, processeur="6 cœurs, 3,2 GHz",
                           date_achat=jour(-900 + n * 120), garantie_mois=36 if n else 31, valeur=890 + n * 60, fournisseur_id=four, budget_id=bud))
        srv = {}
        for n, (nom, role) in enumerate((("DC01", "Annuaire, DNS, DHCP"), ("PARC01", "MCIE ITSM"), ("SAUV01", "Sauvegardes"))):
            srv[nom] = cree("ordinateur", nom=nom, type_id=ref("type_actif", "Machine virtuelle" if n < 2 else "Serveur"), statut_id=serv, modele="Serveur", serie="SRV%04d" % (n + 1), lieu_id=lieux["Salle serveurs"], technicien_id=gens["l.petit"]["id"],
                            ip="192.168.10.%d" % (10 + n), os="Debian GNU/Linux 13 (trixie)" if n else "Windows Server 2025", ram_mo=8192, disque_go=200, contrat_id=ct, commentaire=role)
        hyp = cree("ordinateur", nom="HYP01", type_id=ref("type_actif", "Serveur"), statut_id=serv, fabricant_id=fab["Fabricant B"], serie="HYP0001", lieu_id=lieux["Salle serveurs"], ip="192.168.10.5", os="Debian GNU/Linux 13 (trixie)", ram_mo=131072, disque_go=4000,
                   contrat_id=ct, date_achat=jour(-700), garantie_mois=60, valeur=6200, technicien_id=gens["l.petit"]["id"])
        sw = cree("reseau", nom="SW-CORE-01", type_id=ref("type_actif", "Commutateur"), statut_id=serv, fabricant_id=fab["Fabricant C"], ports=48, serie="SWC0001", ip="192.168.10.2", lieu_id=lieux["Salle serveurs"], valeur=1450)
        fw = cree("reseau", nom="RFW01", type_id=ref("type_actif", "Pare-feu"), statut_id=serv, serie="FW0001", ip="192.168.10.1", lieu_id=lieux["Salle serveurs"])
        cree("reseau", nom="AP-OPEN-01", type_id=ref("type_actif", "Point d'accès Wi-Fi"), statut_id=serv, serie="AP0001", ip="192.168.10.30", lieu_id=lieux["Open space"])
        for a, b, t in [(srv["DC01"], hyp, "heberge"), (srv["PARC01"], hyp, "heberge"), (hyp, sw, "depend"), (sw, fw, "connecte")] + [(x, srv["DC01"], "depend") for x in pc]:
            inserer("relation", dict(a=a, b=b, type=t))
        for n in range(5):
            m = cree("moniteur", nom="Écran %02d" % (n + 1), type_id=ref("type_actif", "Écran LCD"), statut_id=serv, fabricant_id=fab["Fabricant B"], taille=24, serie="MON%04d" % n, valeur=160)
            inserer("relation", dict(a=pc[n], b=m, type="connecte"))
        imp = cree("imprimante", nom="IMP-COMPTA", type_id=ref("type_actif", "Multifonction"), statut_id=serv, serie="PRN0001", ip="192.168.20.200", lieu_id=lieux["Bureau comptabilité"], pages=48213)
        cree("telephone", nom="Téléphone I. Benali", type_id=ref("type_actif", "Smartphone"), statut_id=serv, utilisateur_id=gens["i.benali"]["id"], serie="TEL0001")
        vp = cree("peripherique", nom="Vidéoprojecteur portable", type_id=ref("type_actif", "Vidéoprojecteur"), statut_id=ref("statut_actif", "En stock"), serie="VP0001", reservable=1)
        cree("ordinateur", nom="PORT-PRET-01", type_id=ref("type_actif", "Portable"), statut_id=ref("statut_actif", "En stock"), serie="PRET0001", reservable=1)
        log = {n: cree("logiciel", nom=n, categorie=c, fabricant_id=f, interdit=x) for n, c, f, x in (("Suite bureautique Pro", "Bureautique", fab["Éditeur bureautique"], 0), ("Antivirus Entreprise", "Sécurité", fab["Éditeur sécurité"], 0),
                                                                                                         ("Retouche photo", "Multimédia", None, 0), ("Partage de fichiers P2P", "Autre", None, 1))}
        for x in pc:
            for n in ("Suite bureautique Pro", "Antivirus Entreprise"):
                inserer("installation", dict(logiciel_id=log[n], actif_id=x, version="24.1", date=jour(-200), auto=0))
        inserer("installation", dict(logiciel_id=log["Partage de fichiers P2P"], actif_id=pc[4], version="3.2", date=jour(-12), auto=0))
        cree("licence", nom="Suite bureautique Pro, 5 postes", logiciel_id=log["Suite bureautique Pro"], type="Par poste", nombre=5, expiration=jour(38), cout=1200, budget_id=bud)
        cree("licence", nom="Antivirus Entreprise", logiciel_id=log["Antivirus Entreprise"], type="Abonnement", nombre=20, expiration=jour(210), cout=640, budget_id=bud)
        cree("certificat", nom="itsm.martinscie.example", type="Certificat TLS", emetteur="Let's Encrypt", expiration=jour(22), technicien_id=gens["l.petit"]["id"])
        cree("certificat", nom="martinscie.example", type="Nom de domaine", expiration=jour(190))
        cree("consommable", nom="Toner noir IMP-COMPTA", type="Cartouche / toner", stock=1, seuil=2, compatible="IMP-COMPTA", prix=89)
        cree("consommable", nom="Câble RJ45 2 m", type="Câble", stock=34, seuil=10, prix=3.5)
        cree("reservation", actif_id=vp, utilisateur_id=gens["s.garnier"]["id"], debut=jour(1) + " 09:00", fin=jour(1) + " 12:00", commentaire="Réunion client")
        for n, t in (("Demande d'informations", "Bonjour,\n\nPouvez-vous préciser le message d'erreur affiché et l'heure à laquelle il apparaît ?\n\nMerci."), ("Prise en charge", "Bonjour,\n\nNous avons bien pris votre demande en charge et revenons vers vous rapidement.")):
            cree("gabarit", nom=n, nature="suivi", contenu=t)
        for t, c, txt in (("Se connecter au Wi-Fi", "Réseau et Internet", "## Étapes\n- Ouvrez la liste des réseaux Wi-Fi\n- Choisissez **MARTINSCIE**\n- Saisissez votre identifiant et votre mot de passe habituels\n\nSi la connexion échoue, créez un ticket."),
                          ("Imprimante : bourrage papier", "Impression", "## Avant d'ouvrir un ticket\n- Éteignez l'imprimante\n- Ouvrez le capot avant et retirez le papier **dans le sens de la sortie**\n- Refermez et rallumez"),
                          ("Reconnaître un message d'hameçonnage", "Sécurité", "## Les signes\n- Un ton pressant ou menaçant\n- Une adresse d'expéditeur inhabituelle\n- Un lien qui ne correspond pas au texte\n\n**Ne cliquez pas** et signalez-le au support.")):
            cree("kb_article", nom=t, categorie_id=ref("categorie", c), contenu=txt, faq=1)
        cree("annonce", nom="Maintenance du réseau ce week-end", niveau="warn", contenu="Coupure d'Internet samedi de 8 h à 10 h.", public=1)
        pj = cree("projet", nom="Migration vers Debian 13", code="DEB13", etat="en_cours", chef_id=gens["l.petit"]["id"], debut=jour(-20), fin=jour(40), description="Mise à niveau des serveurs Linux.")
        for n, e, a, z in (("Inventaire des serveurs", "fait", -20, -15), ("Maquette et tests", "en_cours", -3, 4), ("Migration de SAUV01", "a_faire", 8, 9), ("Bilan", "a_faire", 38, 39)):
            cree("projet_tache", nom=n, projet_id=pj, etat=e, utilisateur_id=gens["l.petit"]["id"], debut=jour(a) + " 09:00", fin=jour(z) + " 17:00", avancement={"fait": 100, "en_cours": 40}.get(e, 0))
        cree("recurrent", nom="Vérifier les sauvegardes", periode="semaine", prochaine=jour(7) + " 08:30", categorie_id=ref("categorie", "Serveurs et sauvegardes"), groupe_id=res, contenu="Contrôler les journaux et tester une restauration.")

        # --- tickets des 3 derniers mois
        sujets = [("L'imprimante de la comptabilité ne répond plus", "Impression", "incident", 4, 3, "n.roche", imp), ("Mot de passe Windows oublié", "Comptes et accès", "incident", 4, 2, "p.leroux", pc[5]), ("Installer la suite bureautique", "Logiciel", "demande", 2, 2, "i.benali", pc[2]),
                  ("Wi-Fi très lent dans l'open space", "Réseau et Internet", "incident", 3, 4, "t.marchand", None), ("Écran noir au démarrage", "Matériel", "incident", 4, 3, "s.garnier", pc[1]), ("Accès au dossier partagé Direction", "Comptes et accès", "demande", 3, 2, "s.garnier", None),
                  ("Messages reçus en retard", "Messagerie", "incident", 3, 3, "i.benali", None), ("Souris à remplacer", "Matériel", "demande", 1, 1, "n.roche", None), ("La sauvegarde de nuit a échoué", "Serveurs et sauvegardes", "incident", 4, 4, "l.petit", srv["SAUV01"]),
                  ("Le logiciel de retouche se ferme tout seul", "Logiciel", "incident", 3, 2, "t.marchand", pc[4])]
        t0 = dt.datetime.now()
        ids = []
        for n in range(46):
            ti, ca, ty, ur, im, de, ac = sujets[n % len(sujets)] if n < 10 else h.choice(sujets)
            te = gens["l.petit"] if ca in ("Réseau et Internet", "Serveurs et sauvegardes", "Messagerie") else gens["k.diallo"]
            age = h.randint(5, 85) if n >= 10 else [0.05, 0.3, 1, 1.4, 2, 3, 3.5, 4, 0.2, 6][n]
            ou = t0 - dt.timedelta(days=age)
            if n >= 10:
                ou = ou.replace(hour=h.randint(8, 17), minute=h.randint(0, 59))
            i = itil.creer(dict(te, _demo=1), "ticket", dict(titre=ti, contenu="Bonjour,\n\n%s. Pouvez-vous m'aider ?\n\nMerci." % ti, type=ty, urgence=ur, impact=im, categorie_id=ref("categorie", ca), demandeurs=[gens[de]["id"]], actifs=[ac] if ac else [],
                                                              source=h.choice(["portail", "portail", "courriel", "telephone"]), ouvert=ecrire_date(ou), attribues=[] if n in (0, 3) else [te["id"]], lieu_id=gens[de]["lieu_id"]))
            ids.append(i)
            t = un("SELECT * FROM itil WHERE id=?", i)
            m = ou + dt.timedelta(minutes=h.randint(5, 90))
            if t["statut"] != "nouveau":
                modifier("itil", i, dict(pris=ecrire_date(min(m, t0))))
            if n >= 10:
                fin = lire_date(t["ttr"]) - dt.timedelta(minutes=h.randint(20, 600)) if h.random() < .82 else lire_date(t["ttr"]) + dt.timedelta(minutes=h.randint(60, 900))
                fin = min(max(fin, m + dt.timedelta(minutes=15)), t0 - dt.timedelta(minutes=5))
                inserer("itil_evt", dict(itil_id=i, nature="tache", auteur_id=te["id"], cible_id=te["id"], date=ecrire_date(m), contenu="Diagnostic et intervention.", duree=h.choice([15, 20, 30, 45, 60, 90]), etat="fait"))
                inserer("itil_evt", dict(itil_id=i, nature="solution", auteur_id=te["id"], date=ecrire_date(fin), contenu="Le problème est corrigé. Merci de vérifier de votre côté.", etat="acceptee"))
                modifier("itil", i, dict(statut="clos", resolu=ecrire_date(fin), clos=ecrire_date(min(fin + dt.timedelta(days=1), t0)), modifie=ecrire_date(fin), note=h.choice([None, 3, 4, 4, 5, 5, 5])))
        executer("DELETE FROM notif")
        k, l, no = gens["k.diallo"], gens["l.petit"], gens["n.roche"]
        itil.acteur(admin, ids[0], "attribue", uid=k["id"])
        itil.evenement(k, ids[0], dict(nature="suivi", contenu="Bonjour Nicolas,\n\nL'imprimante affiche-t-elle un message sur son écran ?"))
        itil.evenement(no, ids[0], dict(nature="suivi", contenu="Oui : « Erreur de communication réseau »."))
        itil.evenement(k, ids[0], dict(nature="suivi", contenu="Le port 12 du commutateur est désactivé, voir avec Laura.", prive=1))
        dem = (dt.datetime.now() + dt.timedelta(1)).replace(hour=10, minute=0, second=0)
        itil.evenement(k, ids[0], dict(nature="tache", contenu="Vérifier le câblage et le port réseau de **IMP-COMPTA**.", duree=30, debut=ecrire_date(dem)))
        itil.maj(k, ids[2], dict(statut="attente"))
        itil.evenement(k, ids[4], dict(nature="solution", contenu="Le câble vidéo était débranché. L'écran fonctionne de nouveau."))
        itil.evenement(l, ids[8], dict(nature="tache", contenu="Relancer la sauvegarde et contrôler l'espace disque.", duree=45, etat="fait"))
        pb = itil.creer(l, "probleme", dict(titre="Coupures Wi-Fi répétées dans l'open space", contenu="Plusieurs tickets signalent la même lenteur.", urgence=3, impact=4, causes="Canal radio saturé par les réseaux voisins.", attribues=[l["id"]], lie_a=ids[3]))
        ch = itil.creer(l, "changement", dict(titre="Mise à jour du pare-feu RFW01", contenu="Passage à la dernière version stable.", urgence=3, impact=4, deploiement="- Sauvegarder la configuration\n- Installer la mise à jour\n- Redémarrer", retour_arriere="Restaurer l'instantané de la VM.",
                                              controle="Accès Internet, VPN, DNS.", prevu_debut=jour(5) + " 18:30", prevu_fin=jour(5) + " 20:00", actifs=[fw], attribues=[l["id"]]))
        itil.lier(l, pb, ch)
        itil.demander_validation(l, ch, gens["c.moreau"]["id"], "Coupure d'Internet de 15 minutes prévue. Êtes-vous d'accord ?")
        itil.demander_validation(l, ch, admin["id"], "Coupure d'Internet de 15 minutes prévue. Êtes-vous d'accord ?")
        executer("DELETE FROM courriel")
    regler({"smtp_actif": smtp})
    return maintenant()
