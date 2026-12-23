# -*- coding: utf-8 -*-
"""MCIE Supervision : données d'exemple. Les hôtes sont fictifs et marqués non surveillés par le réseau : seules des mesures passées sont créées."""
import datetime as dt
import math
import random
import secrets
import time

from mcsocle import objets
from mcsocle.core import Erreur, ecrire_date, executer, hacher, inserer, maintenant, modifier, tx, un, val

from . import api, moteur


def remplir():
    if val("SELECT count(*) FROM hote"):
        raise Erreur("La base contient déjà des hôtes : les exemples ne sont ajoutés que dans une base vide.")
    adm = un("SELECT * FROM utilisateur WHERE profil='admin' ORDER BY id")
    h, t = random.Random(8), int(time.time())
    g = lambda n: val("SELECT id FROM groupe_hote WHERE nom=?", n)
    mod = lambda n: val("SELECT id FROM modele WHERE nom=?", n)
    with tx():
        for lo, pr, no, p in (("l.petit", "Laura", "Petit", "superviseur"), ("k.diallo", "Karim", "Diallo", "operateur"), ("c.moreau", "Claire", "Moreau", "lecteur")):
            i = objets.enregistrer(adm, "utilisateur", dict(login=lo, prenom=pr, nom=no, profil=p, actif=1, mail=lo + "@martinscie.example"))
            modifier("utilisateur", i, dict(mdp_hash=hacher(secrets.token_urlsafe(20))))
        H = {}
        # adresses de documentation (RFC 5737) : aucune machine réelle n'est interrogée
        for n, (nom, ad, gr, pa, ms) in enumerate((("RFW01", "192.0.2.1", "Réseau", None, ["Équipement réseau, SNMP"]), ("SW-CORE-01", "192.0.2.2", "Réseau", "RFW01", ["Équipement réseau, SNMP"]), ("AP-OPEN-01", "192.0.2.30", "Réseau", "SW-CORE-01", []), ("HYP01", "192.0.2.5", "Serveurs", "SW-CORE-01", ["Linux, agent MCIE"]),
                                                   ("DC01", "192.0.2.10", "Serveurs", "HYP01", ["Windows, agent MCIE", "Serveur DNS"]), ("PARC01", "192.0.2.11", "Serveurs", "HYP01", ["Linux, agent MCIE", "Serveur SSH"]), ("SAUV01", "192.0.2.12", "Serveurs", "SW-CORE-01", ["Linux, agent MCIE", "Serveur SSH"]),
                                                   ("SMNAS01", "192.0.2.20", "Serveurs", "SW-CORE-01", ["Serveur SSH"]), ("www.martinscie.example", "192.0.2.80", "Sites web", None, ["Site web"]))):
            i = H[nom] = objets.enregistrer(adm, "hote", dict(nom=nom, adresse=ad, groupe_id=g(gr), parent_id=H.get(pa), actif=1))
            for m in ms:
                executer("INSERT OR IGNORE INTO hote_modele VALUES(?,?)", i, mod(m))
                moteur.appliquer_modele(i, mod(m))
            if any("agent MCIE" in m for m in ms):
                modifier("hote", i, dict(agent_vu=maintenant(), agent_version="1.0.0", agent_infos='{"systeme":"%s","coeurs":4}' % ("Windows Server 2025" if nom == "DC01" else "Debian GNU/Linux 13 (trixie)")))
                m = maintenant()
                for n_, cle, un_, sec in (("Disque / utilisé", "disque.utilise[/]", "%", 0), ("eth0 : débit reçu", "reseau.recu[eth0]", "bit/s", 0), ("eth0 : débit envoyé", "reseau.envoye[eth0]", "bit/s", 0)):
                    e = inserer("element", dict(nom=n_, hote_id=i, sonde="agent", cible=cle, unite=un_, intervalle=60, valeur_type="nombre", actif=1, cree=m, modifie=m, decouverte="agent"))
                    if un_ == "%":
                        inserer("declencheur", dict(nom="Disque / presque plein sur {HOTE} : {VALEUR}", element_id=e, fonction="dernier", periode=0, operateur=">", seuil="90", retour="85", gravite="4", actif=1, etat=0, cree=m, modifie=m))
        base = {"cpu.utilise": (22, 14), "memoire.utilise": (58, 6), "swap.utilise": (4, 2), "cpu.charge": (.4, .3), "disque.utilise[/]": (47, 1), "reseau.recu[eth0]": (9e6, 6e6), "reseau.envoye[eth0]": (3e6, 2e6), "temps": (1.8, .7), "perte": (0, 0), "etat": (1, 0), "22": (1, 0), "systemd.echecs": (0, 0), "systeme.uptime": (864000, 0),
                "1.3.6.1.2.1.1.3.0": (4320000, 0), "debian.org": (14, 5), "https://{ADRESSE}/code": (200, 0), "https://{ADRESSE}/temps": (320, 90), "{ADRESSE}:443": (11, 0)}
        from mcsocle.core import tous
        for e in tous("SELECT e.*,h.nom hote FROM element e JOIN hote h ON h.id=e.hote_id"):
            cle = (e["cible"] or "") + ((e["option"] or "") if e["sonde"] == "http" else "")
            if e["valeur_type"] == "texte":
                modifier("element", e["id"], dict(texte=e["hote"] if "Nom" in e["nom"] else "Équipement de démonstration", date=t))
                continue
            if cle not in base:
                continue
            b, v = base[cle]
            if e["hote"] == "SAUV01" and cle.startswith("disque"):
                b, v = 93, .3
            if e["hote"] == "HYP01" and cle == "cpu.utilise":
                b, v = 61, 15
            l = []
            for k in range(0, 30 * 24 * 4 if v else 24 * 4):       # 30 jours, une mesure par quart d'heure ; puis la dernière heure à la minute
                s = t - k * 900
                j = math.sin((s % 86400) / 86400 * 2 * math.pi - 2)
                l.append((e["id"], s, max(0, round(b + v * j + h.gauss(0, v / 3 if v else 0), 3))))
            l += [(e["id"], t - k * 60, max(0, round(b + v * math.sin(k / 9) * .4 + h.gauss(0, v / 5 if v else 0), 3))) for k in range(1, 60)]
            for x in l:
                executer("INSERT OR REPLACE INTO mesure VALUES(?,?,?)", *x)
            modifier("element", e["id"], dict(valeur=l[0][2], date=t))
        executer("UPDATE hote SET cree=?", ecrire_date(dt.datetime.now() - dt.timedelta(45)))
        # problèmes passés et en cours
        def pb(hote, motif, il_y_a, dur, valeur="", pris=0):
            d = un("SELECT d.*,e.unite FROM declencheur d JOIN element e ON e.id=d.element_id WHERE e.hote_id=? AND d.nom LIKE ?", H[hote], motif)
            a = dt.datetime.now() - dt.timedelta(hours=il_y_a)
            i = inserer("probleme", dict(declencheur_id=d["id"], hote_id=H[hote], nom=d["nom"].replace("{HOTE}", hote).replace("{VALEUR}", valeur), gravite=int(d["gravite"]), debut=ecrire_date(a), fin=ecrire_date(a + dt.timedelta(hours=dur)) if dur else None, valeur=valeur, pris=pris))
            if not dur:
                executer("UPDATE declencheur SET etat=1 WHERE id=?", d["id"])
            return i
        for a in (("SMNAS01", "%ne répond plus", 410, .6), ("DC01", "%redémarré%", 300, .2), ("HYP01", "Processeur%", 190, 1.4, "94 %"), ("www.martinscie.example", "%est lent%", 120, .8, "4210 ms"), ("AP-OPEN-01", "%ne répond plus", 96, 2.2), ("PARC01", "Mémoire%", 50, .5, "95 %"), ("AP-OPEN-01", "%ne répond plus", 1.1, 0)):
            pb(*a)
        p = pb("SAUV01", "Disque%", 5, 0, "93 %", 1)
        inserer("probleme_note", dict(probleme_id=p, date=maintenant(), auteur_id=val("SELECT id FROM utilisateur WHERE login='k.diallo'"), texte="Pris en compte. Nettoyage des anciennes sauvegardes prévu ce soir."))
        pb("www.martinscie.example", "Le certificat%", 30, 0, "11 j")
        P = {"RFW01": (430, 60), "SW-CORE-01": (430, 210), "AP-OPEN-01": (180, 330), "HYP01": (430, 370), "SAUV01": (640, 330), "SMNAS01": (780, 210), "DC01": (320, 520), "PARC01": (540, 520)}
        db = lambda x: val("SELECT id FROM element WHERE hote_id=? AND cible='reseau.recu[eth0]'", H[x])
        import json
        inserer("carte", dict(nom="Réseau du siège", modifie=maintenant(), donnees=json.dumps(dict(noeuds=[dict(id="n0", hote=None, nom="Internet", x=430, y=45)] + [dict(id=k, hote=H[k], nom="", x=x, y=y + 75) for k, (x, y) in P.items()],
                                                                                                    liens=[dict(a="n0", b="RFW01", element=None)] + [dict(a=a, b=b, element=db(b) if b in ("HYP01", "SAUV01") else None) for a, b in (("RFW01", "SW-CORE-01"), ("SW-CORE-01", "AP-OPEN-01"), ("SW-CORE-01", "HYP01"), ("SW-CORE-01", "SAUV01"), ("SW-CORE-01", "SMNAS01"), ("HYP01", "DC01"), ("HYP01", "PARC01"))]))))
        cpu = [val("SELECT id FROM element WHERE hote_id=? AND cible='cpu.utilise'", H[x]) for x in ("HYP01", "DC01", "PARC01")]
        inserer("graphique", dict(nom="Processeur des serveurs", elements=json.dumps(cpu), auteur_id=adm["id"]))
        objets.enregistrer(adm, "alerte", dict(nom="Prévenir l'équipe", gravite="3", canal="courriel", utilisateur_id=val("SELECT id FROM utilisateur WHERE login='l.petit'"), delai=2, repeter=60, retablissement=1, actif=1))
        moteur.tendances()
        # les hôtes d'exemple gardent leurs mesures : la surveillance réelle de leurs éléments est arrêtée
        executer("UPDATE element SET prochain=? WHERE hote_id IS NOT NULL", t + 3650 * 86400)
        executer("UPDATE declencheur SET actif=0 WHERE fonction='absence' AND element_id IN (SELECT id FROM element WHERE hote_id IS NOT NULL)")
    _ = api
