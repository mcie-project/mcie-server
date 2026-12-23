# -*- coding: utf-8 -*-
"""MCIE Supervision : mesures (ping, TCP, HTTP, certificat, DNS, SNMP, agent Zabbix), sans programme extérieur."""
import http.client
import os
import random
import re
import socket
import ssl
import struct
import threading
import time
import urllib.parse


class Echec(Exception):
    """Mesure impossible ; le texte est affiché à côté de l'élément."""


def _adresse(h, famille=socket.AF_UNSPEC):
    if not h:
        raise Echec("Adresse de l'hôte non renseignée")
    try:
        return socket.getaddrinfo(h, None, famille, socket.SOCK_DGRAM)[0]
    except OSError:
        raise Echec("Nom introuvable : %s" % h)


# ------------------------------------------------------------------ ping
def _somme(d):
    if len(d) % 2:
        d += b"\0"
    s = sum(struct.unpack("!%dH" % (len(d) // 2), d))
    s = (s >> 16) + (s & 0xFFFF)
    return ~(s + (s >> 16)) & 0xFFFF


def ping(hote, delai=2.0, n=3):
    """Renvoie (reçus, envoyés, temps moyen en ms)."""
    fam, _, _, _, ad = _adresse(hote)
    v6 = fam == socket.AF_INET6
    try:
        s = socket.socket(fam, socket.SOCK_DGRAM, socket.IPPROTO_ICMPV6 if v6 else socket.IPPROTO_ICMP)
    except PermissionError:
        raise Echec("Ping non autorisé : sysctl net.ipv4.ping_group_range (relancez install.sh)")
    tps = []
    with s:
        for k in range(n):
            corps = struct.pack("!d", time.time()) + os.urandom(24)
            ent = struct.pack("!BBHHH", 128 if v6 else 8, 0, 0, 0, k)
            ent = struct.pack("!BBHHH", 128 if v6 else 8, 0, 0 if v6 else _somme(ent + corps), 0, k)
            t = time.perf_counter()
            try:
                s.sendto(ent + corps, ad)
                fin = t + delai
                while True:
                    s.settimeout(max(0.001, fin - time.perf_counter()))
                    r = s.recv(2048)
                    if r[0] in (0, 129) and r[8:] == corps:
                        tps.append((time.perf_counter() - t) * 1000)
                        break
            except OSError:
                pass
            if k < n - 1:
                time.sleep(0.15)
    return len(tps), n, (sum(tps) / len(tps) if tps else None)


_cache, _verrous, _global = {}, {}, threading.Lock()


def _ping_partage(h, delai):
    """État, temps et pertes d'un même hôte viennent d'une seule série de pings."""
    with _global:
        v = _verrous.setdefault(h, threading.Lock())
    with v:
        c = _cache.get(h)
        if not c or time.time() - c[0] > 8:
            c = _cache[h] = (time.time(), ping(h, min(delai, 2)))
        return c[1]


# ------------------------------------------------------------------ TCP, HTTP, certificat
def tcp(h, port, delai):
    t = time.perf_counter()
    try:
        socket.create_connection((h, port), delai).close()
        return (time.perf_counter() - t) * 1000
    except OSError:
        return None


def _http(url, delai, sauts=4):
    p = urllib.parse.urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise Echec("Adresse web invalide")
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE        # le certificat a sa propre mesure
    c = http.client.HTTPSConnection(p.hostname, p.port, timeout=delai, context=ctx) if p.scheme == "https" else http.client.HTTPConnection(p.hostname, p.port, timeout=delai)
    try:
        c.request("GET", (p.path or "/") + ("?" + p.query if p.query else ""), headers={"User-Agent": "MCIE-Supervision", "Accept": "*/*"})
        r = c.getresponse()
        if r.status in (301, 302, 303, 307, 308) and r.getheader("Location") and sauts:
            return _http(urllib.parse.urljoin(url, r.getheader("Location")), delai, sauts - 1)
        return r.status, r.read(1048576)
    finally:
        c.close()


def certificat(cible, delai):
    h, _, port = cible.rpartition(":") if re.search(r":\d+$", cible) else (cible, "", "443")
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    with socket.create_connection((h, int(port)), delai) as s, ctx.wrap_socket(s, server_hostname=h) as t:
        der = t.getpeercert(True)
    # date de fin lue dans le certificat même s'il n'est pas reconnu : 2e horodatage de la structure « Validity »
    d = re.findall(rb"\x17\x0d(\d{12}Z)|\x18\x0f(\d{14}Z)", der)
    if len(d) < 2:
        raise Echec("Certificat illisible")
    fin = (d[1][0] or d[1][1]).decode()
    fin = ("20" if int(fin[:2]) < 50 else "19") + fin if len(fin) == 13 else fin
    import calendar
    return round((calendar.timegm(time.strptime(fin, "%Y%m%d%H%M%SZ")) - time.time()) / 86400, 1)


# ------------------------------------------------------------------ DNS
def dns(serveur, nom, delai):
    fam, _, _, _, ad = _adresse(serveur)
    i = random.randrange(65536)
    q = struct.pack("!HHHHHH", i, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(x)]) + x for x in nom.strip(".").encode("idna").split(b".")) + b"\0" + struct.pack("!HH", 1, 1)
    with socket.socket(fam, socket.SOCK_DGRAM) as s:
        s.settimeout(delai)
        t = time.perf_counter()
        s.sendto(q, (ad[0], 53) + tuple(ad[2:]))
        while True:
            r = s.recv(4096)
            if len(r) >= 12 and r[:2] == q[:2]:
                break
    code = r[3] & 15
    if code:
        raise Echec("Réponse DNS en erreur (%s)" % {2: "échec du serveur", 3: "nom inexistant", 5: "refusé"}.get(code, code))
    return (time.perf_counter() - t) * 1000


# ------------------------------------------------------------------ SNMP v1 / v2c
def _tlv(t, d):
    n = len(d)
    l = bytes([n]) if n < 128 else (lambda b: bytes([128 | len(b)]) + b)(n.to_bytes((n.bit_length() + 7) // 8, "big"))
    return bytes([t]) + l + d


def _entier(n):
    return _tlv(2, n.to_bytes(n.bit_length() // 8 + 1, "big", signed=True))


def _oid(o):
    p = [int(x) for x in o.strip(".").split(".")]
    r = bytearray([p[0] * 40 + p[1]])
    for x in p[2:]:
        b = [x & 127]
        while x > 127:
            x >>= 7
            b.append(128 | x & 127)
        r += bytes(reversed(b))
    return bytes(r)


def _lire(d, i=0):
    if i + 2 > len(d):
        raise Echec("Réponse SNMP tronquée")
    t, n, i = d[i], d[i + 1], i + 2
    if n & 128:
        k = n & 127
        n, i = int.from_bytes(d[i:i + k], "big"), i + k
    return t, d[i:i + n], i + n


def _lire_oid(d):
    r, x = [d[0] // 40, d[0] % 40], 0
    for b in d[1:]:
        x = x << 7 | b & 127
        if not b & 128:
            r.append(x)
            x = 0
    return ".".join(map(str, r))


def snmp(h, communaute, oid, version="2c", port=161, delai=3.0, suivant=False):
    """GET (ou GETNEXT) ; renvoie (oid, valeur)."""
    if not re.fullmatch(r"\.?\d+(\.\d+)+", oid or ""):
        raise Echec("OID invalide")
    fam, _, _, _, ad = _adresse(h)
    rid = random.randrange(1, 2 ** 31)
    pdu = _tlv(0xA1 if suivant else 0xA0, _entier(rid) + _entier(0) + _entier(0) + _tlv(0x30, _tlv(0x30, _tlv(6, _oid(oid)) + b"\x05\x00")))
    m = _tlv(0x30, _entier(0 if version == "1" else 1) + _tlv(4, (communaute or "public").encode()) + pdu)
    with socket.socket(fam, socket.SOCK_DGRAM) as s:
        s.settimeout(delai / 2)
        for essai in range(2):
            try:
                s.sendto(m, (ad[0], port) + tuple(ad[2:]))
                while True:
                    _, corps, _ = _lire(s.recv(65535))
                    _, _, i = _lire(corps)
                    _, _, i = _lire(corps, i)
                    _, p, _ = _lire(corps, i)
                    _, r, i = _lire(p)
                    if int.from_bytes(r, "big", signed=True) == rid:
                        break
                break
            except socket.timeout:
                if essai:
                    raise Echec("Pas de réponse SNMP (adresse, communauté ou pare-feu)")
    _, err, i = _lire(p, i)
    _, _, i = _lire(p, i)
    if int.from_bytes(err, "big"):
        raise Echec("OID inconnu de l'équipement")
    _, l, _ = _lire(p, i)
    _, vb, _ = _lire(l)
    _, o, i = _lire(vb)
    t, v, _ = _lire(vb, i)
    if t in (0x80, 0x81, 0x82):
        raise Echec("OID inconnu de l'équipement")
    if t == 2:
        v = int.from_bytes(v, "big", signed=True)
    elif t in (0x41, 0x42, 0x43, 0x46, 0x47):
        v = int.from_bytes(v, "big")
    elif t == 0x40:
        v = ".".join(map(str, v))
    elif t == 6:
        v = _lire_oid(v)
    else:
        try:
            v = v.rstrip(b"\0").decode("utf-8")
            if any(ord(x) < 32 and x not in "\r\n\t" for x in v):
                raise ValueError
        except ValueError:
            v = v.hex(":") if isinstance(v, bytes) else v.encode().hex(":")
    return _lire_oid(o), v


def snmp_parcours(h, communaute, racine, version="2c", port=161, maxi=600):
    """Parcours d'une colonne : {dernier numéro: valeur}."""
    r, o = {}, racine
    while len(r) < maxi:
        try:
            n, v = snmp(h, communaute, o, version, port, suivant=True)
        except Echec as e:
            if "OID" in str(e) and r:
                break
            raise
        if not n.startswith(racine + ".") or n == o:
            break
        r[n[len(racine) + 1:]] = v
        o = n
    return r


# ------------------------------------------------------------------ agent Zabbix (mode passif)
def zabbix(h, port, cle, delai):
    d = cle.encode()
    with socket.create_connection((h, port), delai) as s:
        s.settimeout(delai)
        s.sendall(b"ZBXD\x01" + struct.pack("<II", len(d), 0) + d)
        r = b""
        while len(r) < 13 or len(r) < 13 + struct.unpack("<I", r[5:9])[0]:
            b = s.recv(65536)
            if not b:
                break
            r += b
            if len(r) > 1048576:
                raise Echec("Réponse trop longue")
    if r[:4] != b"ZBXD":
        raise Echec("L'agent a fermé la connexion : ajoutez l'adresse de ce serveur dans « Server= » de zabbix_agentd.conf" if not r else "Réponse inattendue de l'agent")
    v = r[13:].split(b"\0", 1)
    if v[0] == b"ZBX_NOTSUPPORTED":
        raise Echec("Clé non prise en charge : %s" % (v[1].decode("utf-8", "replace")[:200] if len(v) > 1 else ""))
    return v[0].decode("utf-8", "replace")


# ------------------------------------------------------------------ aiguillage
def mesurer(e, h, delai):
    """e : élément, h : hôte. Renvoie un nombre ou un texte ; lève Echec."""
    ad = (h["adresse"] or "").strip()
    cible = (e["cible"] or "").replace("{ADRESSE}", ad).replace("{HOTE}", h["nom"]).strip()
    op = (e["option"] or "").strip()
    try:
        if e["sonde"] == "ping":
            r, n, t = _ping_partage(ad, delai)
            if cible == "temps":
                if t is None:
                    raise Echec("Pas de réponse")
                return round(t, 2)
            return round(100 * (n - r) / n, 1) if cible == "perte" else int(r > 0)
        if e["sonde"] == "tcp":
            hh, _, p = cible.rpartition(":")
            if not p.isdigit():
                raise Echec("Indiquez un numéro de port")
            _adresse(hh or ad)
            t = tcp(hh or ad, int(p), delai)
            if op == "temps":
                if t is None:
                    raise Echec("Port fermé ou injoignable")
                return round(t, 2)
            return int(t is not None)
        if e["sonde"] == "http":
            t = time.perf_counter()
            code, corps = _http(cible, delai)
            if op == "temps":
                return round((time.perf_counter() - t) * 1000, 1)
            if op.startswith("contient:"):
                return int(op[9:].strip() in corps.decode("utf-8", "replace"))
            return code
        if e["sonde"] == "cert":
            return certificat(cible or ad, delai)
        if e["sonde"] == "dns":
            return round(dns(ad, cible or "debian.org", delai), 2)
        if e["sonde"] == "snmp":
            return snmp(ad, h["snmp_communaute"], cible.lstrip("."), h["snmp_version"] or "2c", h["snmp_port"] or 161, delai)[1]
        if e["sonde"] == "zabbix":
            _adresse(ad)
            return zabbix(ad, h["agent_port"] or 10050, cible, delai)
    except Echec:
        raise
    except socket.timeout:
        raise Echec("Délai dépassé")
    except ConnectionRefusedError:
        raise Echec("Connexion refusée")
    except (OSError, ValueError, http.client.HTTPException, struct.error, IndexError, UnicodeError) as x:
        raise Echec(str(x)[:200] or type(x).__name__)
    raise Echec("Ce type d'élément attend des données envoyées par un agent")
