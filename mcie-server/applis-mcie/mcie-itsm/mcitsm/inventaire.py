# -*- coding: utf-8 -*-
"""MCIE ITSM : inventaire automatique, compatible avec GLPI Agent (messages JSON « contact » et « inventory »)."""
import base64
import hmac
import ipaddress
import json
import re
import zlib

from . import schema as S
from .core import Erreur, executer, inserer, journal, maintenant, modifier, param, sans_accent, tous, tx, un, val

MAX = 60 * 1048576
FAUX = {"", "0", "none", "n/a", "to be filled by o.e.m.", "default string", "system serial number", "not specified", "unknown", "123456789", "0123456789",
        "chassis serial number", "o.e.m.", "empty", "not applicable", "invalid", "system manufacturer", "system product name", "base board serial number"}


def propre(v):
    v = re.sub(r"\s+", " ", str(v if v is not None else "")).strip()
    return "" if v.lower() in FAUX or re.fullmatch(r"(0+|f+|x+|\.+|-+)", v, re.I) else v[:250]


def _entier(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def autorise(ip, entete):
    p = param()
    if not p["inventaire_actif"]:
        raise Erreur("Inventory is disabled", 403)
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        a = getattr(a, "ipv4_mapped", None) or a
    except ValueError:
        raise Erreur("Adresse inconnue", 403)
    ok = False
    for r in re.split(r"[,;\s]+", p["inventaire_reseaux"]):
        try:
            ok = ok or bool(r) and a in ipaddress.ip_network(r, strict=False)
        except ValueError:
            pass
    if not ok:
        raise Erreur("Adresse %s non autorisée pour l'inventaire" % a, 403)
    if p["inventaire_user"]:
        try:
            x = base64.b64decode((entete or "").partition(" ")[2]).decode("utf-8")
        except ValueError:
            x = ""
        if not hmac.compare_digest(x.encode(), ("%s:%s" % (p["inventaire_user"], p["inventaire_mdp"])).encode()):
            raise Erreur("Authentification de l'agent requise", 401)


def decompresser(brut, typ):
    typ = (typ or "").split(";")[0].strip().lower()
    if "zlib" in typ:
        bits = 15
    elif "gzip" in typ or brut[:2] == b"\x1f\x8b":
        bits = 31
    elif "deflate" in typ:
        bits = -15
    elif brut[:1] == b"\x78":
        bits = 15
    else:
        return brut
    try:
        d = zlib.decompressobj(bits)
        r = d.decompress(brut, MAX)
    except zlib.error:
        raise Erreur("Contenu compressé illisible", 400)
    if d.unconsumed_tail:
        raise Erreur("Inventaire trop volumineux", 413)
    return r


def repondre(brut, typ, ip, agentid=""):
    """Traite une requête d'agent et renvoie le dictionnaire de réponse."""
    t = decompresser(brut, typ).lstrip()
    if t[:1] == b"<":
        # premier contact d'un GLPI Agent neuf : « PROLOG » en XML ; une réponse JSON lui indique le protocole à utiliser ensuite
        if agentid and re.search(rb"<QUERY>\s*PROLOG\s*</QUERY>", t[:5000]):
            return {"status": "ok", "expiration": max(1, param("inventaire_heures"))}
        raise Erreur("Ancien format XML non pris en charge : utilisez GLPI Agent 1.0 ou plus récent.", 400)
    try:
        d = json.loads(t.decode("utf-8", "replace"))
    except ValueError:
        raise Erreur("JSON illisible", 400)
    if not isinstance(d, dict):
        raise Erreur("Message inattendu", 400)
    action, heures = d.get("action") or "inventory", max(1, param("inventaire_heures"))
    if action in ("contact", "prolog"):
        _agent(d, ip)
        r = {"status": "ok", "expiration": heures}
        taches = d.get("enabled-tasks") or d.get("installed-tasks") or ["inventory"]
        if "inventory" in taches:
            r["tasks"] = {"inventory": {"server": "glpi", "version": "10.0"}}     # valeurs attendues par l'agent
        autres = [x for x in taches if x != "inventory"]
        if autres:
            r["disabled"] = autres
        return r
    if action == "get_params":
        return {"status": "ok", "expiration": heures}
    if action in ("inventory", "netinventory", "netdiscovery", "snmp"):
        if not isinstance(d.get("content"), dict) or not d.get("deviceid"):
            raise Erreur("Inventaire incomplet : deviceid ou content absent", 400)
        importer(d, ip)
        return {"status": "ok", "expiration": heures}
    raise Erreur("Query '%s' is not supported." % str(action)[:40], 501)


def _agent(d, ip):
    did = str(d.get("deviceid") or "")[:250]
    if not did:
        raise Erreur("deviceid absent", 400)
    c = d.get("content") if isinstance(d.get("content"), dict) else {}
    x = dict(contact=maintenant(), ip=ip)
    ver = propre(d.get("version") or c.get("versionclient"))
    if ver:
        x["version"] = ver
    if d.get("tag"):
        x["etiquette"] = propre(d["tag"])
    a = un("SELECT * FROM agent WHERE deviceid=?", did)
    if a:
        modifier("agent", a["id"], x)
        return un("SELECT * FROM agent WHERE id=?", a["id"])
    return un("SELECT * FROM agent WHERE id=?", inserer("agent", dict(x, deviceid=did)))


def _liste(c, k):
    v = c.get(k)
    v = [v] if isinstance(v, dict) else v if isinstance(v, list) else []
    return [x for x in v if isinstance(x, dict)]


def _dico(c, k):
    return c[k] if isinstance(c.get(k), dict) else {}


def _nommer(table, nom):
    nom = propre(nom)
    if not nom:
        return None
    i = val("SELECT id FROM %s WHERE sansaccent(nom)=?" % table, sans_accent(nom))
    return i or inserer(table, dict(nom=nom, cree=maintenant(), modifie=maintenant()))


def _principale(reseaux, passerelle):
    """Carte réseau principale : celle de la passerelle, sinon la première carte physique active."""
    v4 = [n for n in reseaux if propre(n.get("ipaddress")) and not str(n["ipaddress"]).startswith(("127.", "169.254."))]
    for n in v4:
        if passerelle and n.get("ipgateway") == passerelle:
            return n
    for n in sorted(v4, key=lambda n: (bool(n.get("virtualdev")), str(n.get("status")).lower() != "up")):
        return n
    return {}


def _type(ch, vm, os_nom):
    if vm and vm.lower() not in ("physical", ""):
        return "Machine virtuelle"
    ch = (ch or "").lower()
    if any(x in ch for x in ("notebook", "laptop", "portable", "convertible", "detachable")):
        return "Portable"
    if "tablet" in ch:
        return "Tablette"
    if any(x in ch for x in ("rack", "blade", "server")) or "server" in (os_nom or "").lower():
        return "Serveur"
    return "Bureau" if ch and ch not in ("unknown", "other") else ""


def _deposer(i, genre, auto, detail=None, nom_defaut="Sans nom"):
    """Crée ou met à jour un matériel. Une valeur corrigée à la main n'est jamais écrasée."""
    auto = {k: v for k, v in auto.items() if v not in ("", None, 0)}
    m = maintenant()
    if i:
        a = un("SELECT * FROM actif WHERE id=?", i)
        try:
            avant = json.loads(a["inventaire_auto"] or "{}")
        except ValueError:
            avant = {}
        prec = avant.get("auto", {})
        d = {k: v for k, v in auto.items() if a.get(k) in (None, "", 0) or str(a.get(k)) == str(prec.get(k))}
        chang = [k for k, v in d.items() if str(a.get(k) or "") != str(v)]
        det = detail if detail is not None else avant.get("detail")
        modifier("actif", i, dict(d, inventaire_auto=json.dumps({"auto": auto, "detail": det}, ensure_ascii=False), inventaire_date=m, supprime=0))
        if chang:
            libs = {c["nom"]: c["lib"] for c in S.TOUS_CHAMPS_ACTIF}
            journal(None, "inventaire", a["genre"], i, "\n".join("%s : %s → %s" % (libs.get(k, k), a.get(k) or "∅", d[k]) for k in chang if not k.endswith("_id")) or "Mise à jour")
        return i
    d = dict(auto, genre=genre, supprime=0, cree=m, modifie=m, inventaire_date=m, statut_id=val("SELECT id FROM statut_actif WHERE nom='En service'"),
             inventaire_auto=json.dumps({"auto": auto, "detail": detail}, ensure_ascii=False))
    d.setdefault("nom", nom_defaut)
    i = inserer("actif", d)
    journal(None, "création par inventaire", genre, i, d["nom"])
    return i


def importer(d, ip):
    c = d["content"]
    genre = {"NetworkEquipment": "reseau", "Printer": "imprimante", "Phone": "telephone"}.get(d.get("itemtype"), "ordinateur")
    with tx():
        if genre in ("reseau", "imprimante") or c.get("network_device"):
            return _snmp(d, c, genre)
        ag = _agent(d, ip)
        hw, bios, osd = _dico(c, "hardware"), _dico(c, "bios"), _dico(c, "operatingsystem")
        if not hw and not bios and d.get("partial") and ag["actif_id"]:
            hw = {}
        serie = propre(bios.get("ssn")) or propre(bios.get("enclosureserial")) or propre(bios.get("msn"))
        nom, uuid = propre(hw.get("name")), propre(hw.get("uuid")).lower()
        i = ag["actif_id"] if ag["actif_id"] and val("SELECT 1 FROM actif WHERE id=?", ag["actif_id"]) else None
        i = i or (uuid and val("SELECT id FROM actif WHERE genre=? AND lower(uuid)=? ORDER BY supprime", genre, uuid))
        i = i or (serie and val("SELECT id FROM actif WHERE genre=? AND serie=? COLLATE NOCASE ORDER BY supprime", genre, serie))
        i = i or (nom and val("SELECT id FROM actif WHERE genre=? AND supprime=0 AND nom=? COLLATE NOCASE AND coalesce(serie,'')='' AND coalesce(uuid,'')=''", genre, nom))
        res = _liste(c, "networks")
        carte = _principale(res, hw.get("defaultgateway"))
        cpus, mem, disques = _liste(c, "cpus"), _liste(c, "memories"), _liste(c, "storages")
        ram = _entier(hw.get("memory")) or sum(_entier(x.get("capacity")) for x in mem)
        disque = sum(_entier(x.get("disksize")) for x in disques if not re.search(r"cd|dvd|rom|removable|usb", "%s %s" % (x.get("type"), x.get("interface")), re.I))
        login = propre(hw.get("lastloggeduser")).split("\\")[-1].split("@")[0] or next((propre(x.get("login")) for x in _liste(c, "users") if x.get("login")), "")
        typ = _type(hw.get("chassis_type"), hw.get("vmsystem"), osd.get("full_name"))
        auto = dict(nom=nom, serie=serie, uuid=uuid, inventaire=propre(bios.get("assettag")), modele=propre(bios.get("smodel")) or propre(bios.get("mmodel")),
                    fabricant_id=_nommer("fabricant", bios.get("smanufacturer") or bios.get("mmanufacturer") or bios.get("bmanufacturer")),
                    type_id=_nommer("type_actif", typ) if typ else None, ip=propre(carte.get("ipaddress")), mac=propre(carte.get("mac")).lower(),
                    os=propre(osd.get("full_name") or " ".join(x for x in (osd.get("name"), osd.get("version")) if x)), domaine=propre(hw.get("workgroup") or osd.get("dns_domain")),
                    processeur=propre(cpus[0].get("name")) + (" × %d" % len(cpus) if len(cpus) > 1 else "") if cpus else "", ram_mo=ram, disque_go=round(disque / 1024) if disque else 0,
                    utilisateur_id=val("SELECT id FROM utilisateur WHERE login=? COLLATE NOCASE AND actif=1", login) if login else None)
        detail = dict(
            systeme=dict(noyau=propre(osd.get("kernel_version")), architecture=propre(osd.get("arch")), installe=propre(osd.get("install_date")), demarre=propre(osd.get("boot_time")), utilisateur=login),
            processeurs=[dict(nom=propre(x.get("name")), coeurs=_entier(x.get("core")), threads=_entier(x.get("thread")), mhz=_entier(x.get("speed"))) for x in cpus[:16]],
            memoires=[dict(mo=_entier(x.get("capacity")), type=propre(x.get("type")), mhz=propre(x.get("speed")), emplacement=propre(x.get("caption"))) for x in mem[:64] if _entier(x.get("capacity"))],
            disques=[dict(nom=propre(x.get("model") or x.get("name")), go=round(_entier(x.get("disksize")) / 1024), type=propre(x.get("type")), serie=propre(x.get("serial"))) for x in disques[:50]],
            volumes=[dict(nom=propre(x.get("letter") or x.get("volumn") or x.get("label")), format=propre(x.get("filesystem")), go=round(_entier(x.get("total")) / 1024, 1), libre=round(_entier(x.get("free")) / 1024, 1),
                          chiffre=propre(x.get("encrypt_status"))) for x in _liste(c, "drives")[:50]],
            reseau=[dict(nom=propre(x.get("description")), ip=propre(x.get("ipaddress") or x.get("ipaddress6")), mac=propre(x.get("mac")), etat=propre(x.get("status"))) for x in res[:60]],
            antivirus=[dict(nom=propre(x.get("name")), version=propre(x.get("version")), actif=bool(x.get("enabled")), a_jour=bool(x.get("uptodate"))) for x in _liste(c, "antivirus")[:10]])
        if d.get("partial"):
            detail = None
        i = _deposer(i, genre, auto, detail, nom or str(d["deviceid"])[:80])
        modifier("agent", ag["id"], dict(actif_id=i, inventaire=maintenant()))
        if param("inventaire_logiciels") and isinstance(c.get("softwares"), list):
            _logiciels(i, _liste(c, "softwares"))
        for x in _liste(c, "monitors")[:12]:
            s = propre(x.get("serial"))
            n = propre(x.get("name") or x.get("caption"))
            if s and n:
                mid = val("SELECT id FROM actif WHERE genre='moniteur' AND serie=? COLLATE NOCASE", s)
                mid = _deposer(mid, "moniteur", dict(nom=n, modele=n, serie=s, fabricant_id=_nommer("fabricant", x.get("manufacturer")), type_id=_nommer("type_actif", "Écran LCD")))
                executer("DELETE FROM relation WHERE type='connecte' AND b=? AND a<>?", mid, i)
                executer("INSERT OR IGNORE INTO relation(a,b,type) VALUES(?,?,'connecte')", i, mid)
        for x in _liste(c, "printers")[:20]:
            s = propre(x.get("serial"))
            if s and propre(x.get("name")):
                pid = val("SELECT id FROM actif WHERE genre='imprimante' AND serie=? COLLATE NOCASE", s)
                pid = _deposer(pid, "imprimante", dict(nom=propre(x["name"]), serie=s, modele=propre(x.get("driver"))))
                executer("INSERT OR IGNORE INTO relation(a,b,type) VALUES(?,?,'connecte')", i, pid)
        return i


def _logiciels(i, l):
    connus = {r["n"]: r["id"] for r in tous("SELECT id, sansaccent(nom) AS n FROM logiciel")}
    ancien = {(r["logiciel_id"], r["version"]) for r in tous("SELECT logiciel_id, version FROM installation WHERE actif_id=? AND auto=1", i)}
    neuf, m = {}, maintenant()
    for x in l[:20000]:
        n = propre(x.get("name"))
        if not n:
            continue
        k = sans_accent(n)
        if k not in connus:
            connus[k] = inserer("logiciel", dict(nom=n, fabricant_id=_nommer("fabricant", x.get("publisher")), cree=m, modifie=m))
        neuf[(connus[k], propre(x.get("version")))] = propre(x.get("install_date"))
    for lid, v in ancien - set(neuf):
        executer("DELETE FROM installation WHERE actif_id=? AND logiciel_id=? AND version=? AND auto=1", i, lid, v)
    for lid, v in set(neuf) - ancien:
        inserer("installation", dict(logiciel_id=lid, actif_id=i, version=v, date=neuf[(lid, v)], auto=1))


def _snmp(d, c, genre):
    n = _dico(c, "network_device")
    if n.get("type") == "Printer":
        genre = "imprimante"
    elif genre == "ordinateur":
        genre = "reseau"
    ips = n.get("ips") if isinstance(n.get("ips"), list) else []
    serie, mac = propre(n.get("serial")), propre(n.get("mac")).lower()
    nom = propre(n.get("name")) or propre(n.get("description")) or (str(ips[0]) if ips else "")
    i = (serie and val("SELECT id FROM actif WHERE genre=? AND serie=? COLLATE NOCASE ORDER BY supprime", genre, serie)) or (
        mac and val("SELECT id FROM actif WHERE genre=? AND lower(mac)=? ORDER BY supprime", genre, mac))
    if not nom and not i:
        raise Erreur("Équipement sans nom, numéro de série ni adresse MAC", 400)
    fw = _liste(c, "firmwares")
    cpt = _dico(c, "pagecounters")
    return _deposer(i or None, genre, dict(nom=nom, serie=serie, mac=mac, ip=propre(ips[0]) if ips else "", modele=propre(n.get("model")), fabricant_id=_nommer("fabricant", n.get("manufacturer")),
                                           firmware=propre(n.get("firmware") or (fw[0].get("version") if fw else "")), **({"ports": len(_liste(c, "network_ports"))} if genre == "reseau" else {"pages": _entier(cpt.get("total"))})))
