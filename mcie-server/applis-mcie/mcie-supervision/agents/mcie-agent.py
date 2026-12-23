#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Agent MCIE Supervision pour Linux : lit /proc et envoie les mesures au serveur (HTTPS). Aucune dépendance.
Configuration : /etc/mcie-agent.conf (SERVEUR, JETON, EMPREINTE). Lancé chaque minute par mcie-agent.timer.
  mcie-agent.py --voir     affiche les mesures sans les envoyer"""
import hashlib
import http.client
import json
import os
import re
import ssl
import subprocess
import sys
import time
from urllib.parse import urlsplit

VERSION = "1.0.0"
CONF = os.environ.get("MCIE_AGENT_CONF", "/etc/mcie-agent.conf")


def lire(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def cpu():
    return [int(x) for x in lire("/proc/stat").split("\n", 1)[0].split()[1:9]]


def mesures():
    v = {}
    a = cpu()
    time.sleep(1)
    b = cpu()
    d = [y - x for x, y in zip(a, b)]
    if sum(d) > 0:
        v["cpu.utilise"] = [round(100 * (1 - (d[3] + d[4]) / sum(d)), 1), "%", "Processeur utilisé"]
        v["cpu.attente_disque"] = [round(100 * d[4] / sum(d), 1), "%", "Processeur : attente du disque"]
    n = os.cpu_count() or 1
    v["cpu.charge"] = [round(os.getloadavg()[0] / n, 2), "", "Charge (1 min) par cœur"]
    m = {k: int(x) for k, x in re.findall(r"^(\w+):\s+(\d+)", lire("/proc/meminfo"), re.M)}
    if m.get("MemTotal"):
        v["memoire.utilise"] = [round(100 * (1 - m.get("MemAvailable", 0) / m["MemTotal"]), 1), "%", "Mémoire utilisée"]
        v["memoire.disponible"] = [m.get("MemAvailable", 0) * 1024, "o", "Mémoire disponible"]
        v["swap.utilise"] = [round(100 * (1 - m.get("SwapFree", 0) / m["SwapTotal"]), 1) if m.get("SwapTotal") else 0, "%", "Échange (swap) utilisé"]
    v["systeme.uptime"] = [int(float((lire("/proc/uptime") or "0").split()[0])), "s", "Durée de fonctionnement"]
    v["systeme.processus"] = [sum(1 for x in os.listdir("/proc") if x.isdigit()), "", "Processus"]
    vus = set()
    for l in lire("/proc/mounts").splitlines():
        dev, point, typ = l.split()[:3]
        if typ not in ("ext2", "ext3", "ext4", "xfs", "btrfs", "zfs", "vfat", "ntfs3", "fuseblk", "nfs", "nfs4", "cifs") or dev in vus or typ in ("nfs", "nfs4", "cifs"):
            continue
        vus.add(dev)
        point = point.replace("\\040", " ")
        try:
            s = os.statvfs(point)
        except OSError:
            continue
        if s.f_blocks:
            v["disque.utilise[%s]" % point] = [round(100 * (s.f_blocks - s.f_bfree) / (s.f_blocks - s.f_bfree + s.f_bavail or 1), 1), "%", "Disque %s utilisé" % point]
            v["disque.libre[%s]" % point] = [s.f_bavail * s.f_frsize, "o", "Disque %s libre" % point]
    for l in lire("/proc/net/dev").splitlines()[2:]:
        i, _, x = l.partition(":")
        i, x = i.strip(), x.split()
        if i != "lo" and not i.startswith(("veth", "docker", "br-", "virbr", "tap", "vnet")) and len(x) > 8:
            v["reseau.recu[%s]" % i] = [int(x[0]), "bit/s", "%s : débit reçu" % i, 1]
            v["reseau.envoye[%s]" % i] = [int(x[8]), "bit/s", "%s : débit envoyé" % i, 1]
    try:
        r = subprocess.run(["systemctl", "list-units", "--state=failed", "--plain", "--no-legend"], capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            v["systemd.echecs"] = [len([l for l in r.stdout.splitlines() if l.strip()]), "", "Services en échec"]
    except (OSError, subprocess.TimeoutExpired):
        pass
    return v


def main():
    c = dict(re.findall(r"^\s*(\w+)\s*=\s*[\"']?(.*?)[\"']?\s*$", lire(CONF), re.M))
    osr = dict(re.findall(r'^(\w+)="?(.*?)"?$', lire("/etc/os-release"), re.M))
    d = dict(version=VERSION, infos=dict(systeme=osr.get("PRETTY_NAME", "Linux"), noyau=os.uname().release, nom=os.uname().nodename, coeurs=os.cpu_count()), valeurs=mesures())
    if "--voir" in sys.argv:
        for k, x in d["valeurs"].items():
            print("%-32s %s %s" % (k, x[0], x[1]))
        return
    if not c.get("SERVEUR") or not c.get("JETON"):
        sys.exit("Renseignez SERVEUR et JETON dans " + CONF)
    u = urlsplit(c["SERVEUR"])
    emp = re.sub(r"[^0-9a-f]", "", c.get("EMPREINTE", "").lower())
    if u.scheme == "https":
        x = ssl.create_default_context()
        if emp:                         # certificat créé par le serveur : on vérifie son empreinte exacte
            x.check_hostname, x.verify_mode = False, ssl.CERT_NONE
        h = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=20, context=x)
    else:
        h = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=20)
    h.connect()
    if u.scheme == "https" and emp and hashlib.sha256(h.sock.getpeercert(True)).hexdigest() != emp:
        sys.exit("Le certificat du serveur n'est pas celui attendu : rien n'a été envoyé. Mettez EMPREINTE à jour si vous l'avez remplacé.")
    h.request("POST", "/agent", json.dumps(d), {"Content-Type": "application/json", "Authorization": "Bearer " + c["JETON"]})
    r = h.getresponse()
    t = r.read().decode("utf-8", "replace")
    if r.status != 200:
        sys.exit("Refusé (%d) : %s" % (r.status, t[:300]))
    print("Envoyé :", t[:200])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ssl.SSLError, http.client.HTTPException) as e:
        sys.exit("Serveur injoignable : %s" % e)
