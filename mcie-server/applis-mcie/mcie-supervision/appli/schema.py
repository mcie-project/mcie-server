# -*- coding: utf-8 -*-
"""MCIE Supervision : objets, réglages et modèles fournis."""
from mcsocle import registre as S
from mcsocle.registre import NOTE, c, ref, sel

S.PROFILS.clear()
S.PROFILS.update({"admin": "Administrateur", "superviseur": "Superviseur (configure)", "operateur": "Opérateur (traite les problèmes)", "lecteur": "Lecteur"})
S.PROFIL_DEFAUT = "lecteur"
S.EQUIPE = ("admin", "superviseur", "operateur")
CONF, OPER = ("admin", "superviseur"), ("admin", "superviseur", "operateur")
S.PARAMS.update({"accueil": "Supervision du système d'information.", "historique_jours": 30, "tendances_jours": 730, "delai_sonde": 5, "sondes_paralleles": 32, "agent_actif": 1, "trappe_port": 0,
                 "reseaux_agents": "127.0.0.0/8, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, ::1/128, fc00::/7", "ldap_profil": "lecteur"})
S.comptes(lire=("admin",))
GRAVITES = [("0", "Non classée"), ("1", "Information"), ("2", "Avertissement"), ("3", "Moyenne"), ("4", "Haute"), ("5", "Désastre")]
SONDES = [("ping", "Ping (ICMP)"), ("tcp", "Port TCP"), ("http", "Site web (HTTP/HTTPS)"), ("cert", "Certificat TLS (jours restants)"), ("dns", "DNS (temps de réponse)"), ("snmp", "SNMP v1 / v2c"), ("zabbix", "Agent Zabbix (passif)"),
          ("agent", "Agent MCIE (reçu)"), ("trappe", "zabbix_sender (reçu)")]
RECUES = ("agent", "trappe")
FONCTIONS = [("dernier", "dernière valeur"), ("moyenne", "moyenne"), ("min", "minimum"), ("max", "maximum"), ("absence", "absence de données (minutes)"), ("change", "la valeur a changé"), ("contient", "le texte contient"), ("sans", "le texte ne contient pas")]

S.objet("groupe_hote", "Groupe d'hôtes", "Groupes d'hôtes", [c("nom", "Nom", requis=1, liste=1), NOTE], ecrire=CONF, creable=1)
S.objet("hote", "Hôte", "Hôtes", [
    c("nom", "Nom", requis=1, liste=1), c("adresse", "Adresse IP ou nom DNS", liste=1), ref("groupe_id", "Groupe", "groupe_hote", liste=1),
    ref("parent_id", "Dépend de l'hôte", "hote", liste=1, aide="commutateur, routeur, hyperviseur… : s'il tombe, les alertes de celui-ci sont retenues"),
    c("actif", "Surveillé", "bool", liste=1, defaut=1), c("description", "Description", "textarea"),
    c("agent_port", "Port de l'agent Zabbix", "int", section="Accès", defaut=10050), c("snmp_communaute", "Communauté SNMP", section="Accès", secret_lecture=1, defaut="public"),
    sel("snmp_version", "Version SNMP", [("2c", "2c"), ("1", "1")], section="Accès", defaut="2c"), c("snmp_port", "Port SNMP", "int", section="Accès", defaut=161)], ecrire=CONF, docs=1, journal=1, choix_plus="adresse")
S.objet("modele", "Modèle", "Modèles", [c("nom", "Nom", requis=1, liste=1), c("description", "Description", "textarea", liste=1)], ecrire=CONF, journal=1)
S.objet("element", "Élément", "Éléments surveillés", [
    c("nom", "Nom", requis=1, liste=1), ref("hote_id", "Hôte", "hote", liste=1), ref("modele_id", "ou modèle", "modele", liste=1), sel("sonde", "Type de mesure", SONDES, requis=1, liste=1, defaut="ping"),
    c("cible", "Paramètre", liste=1, aide="ping : etat, temps ou perte ; TCP : port ; web : adresse https://… ; certificat : nom:443 ; DNS : nom à résoudre ; SNMP : OID ; Zabbix : clé, ex. system.cpu.load[all,avg1]"),
    c("option", "Option", aide="web : code, temps, ou contient:texte ; TCP : etat ou temps"),
    c("intervalle", "Intervalle (secondes)", "int", defaut=60, liste=1), c("unite", "Unité", liste=1, aide="%, o, bit/s, ms…"),
    sel("valeur_type", "Valeur", [("nombre", "Nombre"), ("texte", "Texte")], defaut="nombre"), c("multiplicateur", "Multiplicateur", "money", aide="ex. 8 pour passer d'octets à bits"),
    c("par_seconde", "Calculer la variation par seconde (compteurs)", "bool"), c("actif", "Actif", "bool", liste=1, defaut=1)], ecrire=CONF, journal=1, choix_plus="(SELECT h.nom FROM hote h WHERE h.id=t.hote_id)")
S.objet("declencheur", "Déclencheur", "Déclencheurs", [
    c("nom", "Nom du problème", requis=1, liste=1, aide="{HOTE} et {VALEUR} sont remplacés"), ref("element_id", "Élément", "element", requis=1, liste=1),
    sel("fonction", "Si", FONCTIONS, requis=1, liste=1, defaut="dernier"), c("periode", "Période (minutes)", "int", defaut=5, liste=1, aide="pour moyenne, minimum, maximum et absence"),
    sel("operateur", "Condition", [(">", "est supérieur à"), ("<", "est inférieur à"), ("=", "est égal à"), ("!=", "est différent de")], defaut=">", liste=1), c("seuil", "Seuil ou texte", liste=1),
    c("retour", "Seuil de rétablissement", aide="facultatif : évite les alertes répétées autour du seuil"), sel("gravite", "Gravité", GRAVITES, requis=1, liste=1, defaut="3"),
    c("actif", "Actif", "bool", liste=1, defaut=1), c("consigne", "Que faire ?", "textarea", aide="affiché avec le problème et dans l'alerte")], ecrire=CONF, journal=1, tri="nom")
S.objet("maintenance", "Maintenance", "Maintenances", [
    c("nom", "Nom", requis=1, liste=1), ref("hote_id", "Hôte", "hote", liste=1), ref("groupe_id", "ou groupe d'hôtes", "groupe_hote", liste=1), c("debut", "Début", "datetime", requis=1, liste=1), c("fin", "Fin", "datetime", requis=1, liste=1), NOTE],
    ecrire=OPER, tri="debut", journal=1)
S.objet("alerte", "Alerte", "Alertes", [
    c("nom", "Nom", requis=1, liste=1), c("actif", "Active", "bool", liste=1, defaut=1), sel("gravite", "À partir de la gravité", GRAVITES, requis=1, liste=1, defaut="3"), ref("groupe_hote_id", "Seulement pour le groupe d'hôtes", "groupe_hote", liste=1),
    c("delai", "Attendre (minutes)", "int", defaut=0, liste=1, aide="le problème est ignoré s'il se termine avant"), c("repeter", "Répéter toutes les (minutes)", "int", defaut=0, aide="0 = une seule fois ; s'arrête quand le problème est pris en compte"),
    c("retablissement", "Prévenir aussi du rétablissement", "bool", defaut=1),
    sel("canal", "Moyen", [("courriel", "Courriel"), ("itsm", "Ticket MCIE ITSM"), ("webhook", "Webhook (JSON)")], requis=1, liste=1, defaut="courriel"),
    ref("utilisateur_id", "Courriel : utilisateur", "utilisateur", section="Destination"), ref("groupe_id", "Courriel : groupe d'utilisateurs", "groupe", section="Destination"),
    c("url", "ITSM ou webhook : adresse", section="Destination", aide="ex. https://192.168.10.11:10980"), c("jeton", "ITSM ou webhook : jeton", section="Destination", secret_lecture=1),
    c("verifier", "Vérifier le certificat", "bool", section="Destination", defaut=1)], lire=CONF, ecrire=CONF, journal=1)
S.COLONNES_PLUS["hote"] = ["jeton TEXT", "agent_vu TEXT", "agent_version TEXT", "agent_infos TEXT"]
S.COLONNES_PLUS["element"] = ["origine_id INTEGER", "valeur REAL", "texte TEXT", "precedente REAL", "brut REAL", "date REAL", "brut_date REAL", "erreur TEXT", "prochain REAL DEFAULT 0", "decouverte TEXT"]
S.COLONNES_PLUS["declencheur"] = ["origine_id INTEGER", "etat INTEGER DEFAULT 0", "change REAL"]
S.SQL.append("""
CREATE TABLE IF NOT EXISTS hote_modele(hote_id INTEGER, modele_id INTEGER, PRIMARY KEY(hote_id, modele_id));
CREATE TABLE IF NOT EXISTS mesure(element_id INTEGER, t INTEGER, v REAL, PRIMARY KEY(element_id, t)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tendance(element_id INTEGER, t INTEGER, mini REAL, moy REAL, maxi REAL, n INTEGER, PRIMARY KEY(element_id, t)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS probleme(id INTEGER PRIMARY KEY AUTOINCREMENT, declencheur_id INTEGER, hote_id INTEGER, nom TEXT, gravite INTEGER, debut TEXT, fin TEXT, valeur TEXT, pris INTEGER DEFAULT 0, masque INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS i_pb ON probleme(fin, debut);
CREATE INDEX IF NOT EXISTS i_pbh ON probleme(hote_id);
CREATE TABLE IF NOT EXISTS probleme_note(id INTEGER PRIMARY KEY, probleme_id INTEGER, date TEXT, auteur_id INTEGER, texte TEXT);
CREATE TABLE IF NOT EXISTS envoi(id INTEGER PRIMARY KEY, probleme_id INTEGER, alerte_id INTEGER, quoi TEXT, date TEXT, ok INTEGER, detail TEXT, t REAL);
CREATE INDEX IF NOT EXISTS i_env ON envoi(probleme_id, alerte_id);
CREATE TABLE IF NOT EXISTS graphique(id INTEGER PRIMARY KEY, nom TEXT, elements TEXT, auteur_id INTEGER);
CREATE TABLE IF NOT EXISTS carte(id INTEGER PRIMARY KEY, nom TEXT, donnees TEXT, modifie TEXT);
""")
EL = "(SELECT id FROM element WHERE hote_id=?1)"
S.CASCADE["hote"] = ["DELETE FROM probleme_note WHERE probleme_id IN (SELECT id FROM probleme WHERE hote_id=?1)", "DELETE FROM envoi WHERE probleme_id IN (SELECT id FROM probleme WHERE hote_id=?1)", "DELETE FROM probleme WHERE hote_id=?1",
                     "DELETE FROM mesure WHERE element_id IN " + EL, "DELETE FROM tendance WHERE element_id IN " + EL, "DELETE FROM declencheur WHERE element_id IN " + EL, "DELETE FROM element WHERE hote_id=?1", "DELETE FROM hote_modele WHERE hote_id=?1",
                     "DELETE FROM maintenance WHERE hote_id=?1", "UPDATE hote SET parent_id=NULL WHERE parent_id=?1"]
S.CASCADE["element"] = ["DELETE FROM probleme_note WHERE probleme_id IN (SELECT id FROM probleme WHERE declencheur_id IN (SELECT id FROM declencheur WHERE element_id=?1))", "DELETE FROM probleme WHERE declencheur_id IN (SELECT id FROM declencheur WHERE element_id=?1)",
                        "DELETE FROM mesure WHERE element_id=?1", "DELETE FROM tendance WHERE element_id=?1", "DELETE FROM declencheur WHERE element_id=?1"]
S.CASCADE["declencheur"] = ["DELETE FROM probleme_note WHERE probleme_id IN (SELECT id FROM probleme WHERE declencheur_id=?1)", "DELETE FROM probleme WHERE declencheur_id=?1"]
S.CASCADE["alerte"] = ["DELETE FROM envoi WHERE alerte_id=?1"]
S.FILTRES["utilisateur"] = lambda u: ("", [])

# modèle : (nom, description, [(nom, sonde, cible, option, intervalle, unité, type, multiplicateur, par_seconde, [déclencheurs])])
# déclencheur : (nom, fonction, période, opérateur, seuil, retour, gravité)
PING = [("Réponse au ping", "ping", "etat", "", 60, "", "nombre", None, 0, [("{HOTE} ne répond plus", "max", 3, "<", "1", "", 5)]),
        ("Temps de réponse", "ping", "temps", "", 60, "ms", "nombre", None, 0, [("Temps de réponse élevé sur {HOTE}", "moyenne", 5, ">", "200", "100", 2)]),
        ("Paquets perdus", "ping", "perte", "", 60, "%", "nombre", None, 0, [("Paquets perdus vers {HOTE} : {VALEUR}", "moyenne", 5, ">", "20", "5", 2)])]
ABSENCE = ("L'agent de {HOTE} n'envoie plus rien", "absence", 5, ">", "5", "", 3)
AGENT = [("Processeur utilisé", "agent", "cpu.utilise", "", 60, "%", "nombre", None, 0, [("Processeur saturé sur {HOTE} : {VALEUR}", "moyenne", 10, ">", "90", "75", 3), ABSENCE]),
         ("Mémoire utilisée", "agent", "memoire.utilise", "", 60, "%", "nombre", None, 0, [("Mémoire presque pleine sur {HOTE} : {VALEUR}", "moyenne", 5, ">", "92", "85", 3)]),
         ("Durée de fonctionnement", "agent", "systeme.uptime", "", 60, "s", "nombre", None, 0, [("{HOTE} a redémarré", "dernier", 0, "<", "600", "", 1)])]
MODELES = [
    ("Ping", "Disponibilité, temps de réponse et pertes. À relier à tous les hôtes.", PING),
    ("Linux, agent MCIE", "Serveur Linux avec l'agent MCIE. Les disques et cartes réseau s'ajoutent seuls.", AGENT + [
        ("Charge (1 min) par cœur", "agent", "cpu.charge", "", 60, "", "nombre", None, 0, [("Charge élevée sur {HOTE} : {VALEUR}", "moyenne", 10, ">", "2", "1.2", 2)]),
        ("Échange (swap) utilisé", "agent", "swap.utilise", "", 60, "%", "nombre", None, 0, [("Mémoire d'échange très utilisée sur {HOTE}", "moyenne", 10, ">", "80", "60", 2)]),
        ("Services en échec", "agent", "systemd.echecs", "", 60, "", "nombre", None, 0, [("{VALEUR} service(s) en échec sur {HOTE}", "min", 3, ">", "0", "", 3)])]),
    ("Windows, agent MCIE", "Poste ou serveur Windows avec l'agent MCIE.", AGENT),
    ("Linux, agent Zabbix", "Serveur Linux avec l'agent Zabbix en mode passif (port 10050).", [
        ("Agent disponible", "zabbix", "agent.ping", "", 60, "", "nombre", None, 0, [("L'agent Zabbix de {HOTE} ne répond plus", "absence", 5, ">", "5", "", 3)]),
        ("Processeur utilisé", "zabbix", "system.cpu.util", "", 60, "%", "nombre", None, 0, [("Processeur saturé sur {HOTE} : {VALEUR}", "moyenne", 10, ">", "90", "75", 3)]),
        ("Mémoire disponible", "zabbix", "vm.memory.size[pavailable]", "", 60, "%", "nombre", None, 0, [("Mémoire presque pleine sur {HOTE}", "moyenne", 5, "<", "8", "15", 3)]),
        ("Disque / utilisé", "zabbix", "vfs.fs.size[/,pused]", "", 300, "%", "nombre", None, 0, [("Disque / presque plein sur {HOTE} : {VALEUR}", "dernier", 0, ">", "90", "85", 4)]),
        ("Durée de fonctionnement", "zabbix", "system.uptime", "", 300, "s", "nombre", None, 0, [("{HOTE} a redémarré", "dernier", 0, "<", "600", "", 1)])]),
    ("Équipement réseau, SNMP", "Commutateur, routeur, point d'accès. Ajoutez ensuite les interfaces depuis la fiche de l'hôte.", [
        ("Nom SNMP", "snmp", "1.3.6.1.2.1.1.5.0", "", 3600, "", "texte", None, 0, []),
        ("Description", "snmp", "1.3.6.1.2.1.1.1.0", "", 3600, "", "texte", None, 0, []),
        ("Durée de fonctionnement", "snmp", "1.3.6.1.2.1.1.3.0", "", 60, "s", "nombre", 0.01, 0, [("{HOTE} a redémarré", "dernier", 0, "<", "600", "", 2), ("{HOTE} ne répond plus en SNMP", "absence", 5, ">", "5", "", 3)])]),
    ("Site web", "Page d'accueil https:// de l'hôte et son certificat. {ADRESSE} est remplacé par l'adresse de l'hôte.", [
        ("Code de réponse", "http", "https://{ADRESSE}/", "code", 60, "", "nombre", None, 0, [("Le site {HOTE} répond {VALEUR}", "min", 3, ">", "399", "", 4), ("Le site {HOTE} ne répond plus", "absence", 5, ">", "5", "", 5)]),
        ("Temps de chargement", "http", "https://{ADRESSE}/", "temps", 60, "ms", "nombre", None, 0, [("Le site {HOTE} est lent : {VALEUR}", "moyenne", 10, ">", "3000", "1500", 2)]),
        ("Certificat, jours restants", "cert", "{ADRESSE}:443", "", 3600, "j", "nombre", None, 0, [("Le certificat de {HOTE} expire dans {VALEUR}", "dernier", 0, "<", "15", "", 3)])]),
    ("Serveur SSH", "Port 22.", [("Port SSH", "tcp", "22", "etat", 60, "", "nombre", None, 0, [("SSH ne répond plus sur {HOTE}", "max", 3, "<", "1", "", 3)])]),
    ("Serveur DNS", "Interroge l'hôte.", [("Réponse DNS", "dns", "debian.org", "", 60, "ms", "nombre", None, 0, [("Le DNS {HOTE} ne répond plus", "absence", 5, ">", "5", "", 4)])]),
]


def modeles_fournis():
    from mcsocle.core import inserer, maintenant
    m = maintenant()
    for nom, desc, els in MODELES:
        i = inserer("modele", dict(nom=nom, description=desc, cree=m, modifie=m))
        for n, so, ci, op, it, un_, vt, mu, ps, ds in els:
            e = inserer("element", dict(nom=n, modele_id=i, sonde=so, cible=ci, option=op, intervalle=it, unite=un_, valeur_type=vt, multiplicateur=mu, par_seconde=ps, actif=1, cree=m, modifie=m))
            for dn, f, p, o, s, r, g in ds:
                inserer("declencheur", dict(nom=dn, element_id=e, fonction=f, periode=p, operateur=o, seuil=s, retour=r, gravite=str(g), actif=1, cree=m, modifie=m))
    for n in ("Serveurs", "Réseau", "Postes", "Sites web"):
        inserer("groupe_hote", dict(nom=n, cree=m, modifie=m))


S.PREMIERE_FOIS.append(modeles_fournis)
