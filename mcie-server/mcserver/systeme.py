# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : état du système (réseau, ressources, disques) et description du réseau géré."""
import ipaddress, json, os, re, time

from .core import DRY, ROOT, run


def lire(chemin, defaut=''):
    """Lecture d'un fichier du système réel (/proc, /sys, /etc/os-release), jamais préfixé."""
    try:
        with open(chemin, encoding='utf-8') as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return defaut
from .modules import C

TYPES_IF = [('ethernet', 'carte réseau'), ('vlan', 'VLAN'), ('bond', 'agrégat (bond)'), ('pont', 'pont (bridge)'), ('alias', 'adresse supplémentaire (alias)'), ('pppoe', 'PPPoE (modem ADSL/VDSL)')]
ROLES = [('vert', 'vert — réseau local'), ('rouge', 'rouge — Internet'), ('bleu', 'bleu — invités'), ('orange', 'orange — DMZ'), ('aucun', 'aucun (membre d\'un pont ou d\'un agrégat)')]

CHAMPS_INTERFACE = [
    C('nom', 'Nom', 'iface', '', 'ex. enp1s0, enp1s0.20 (VLAN 20), br0, bond0', requis=True),
    C('type', 'Type', 'choix', 'ethernet', '', choix=TYPES_IF),
    C('role', 'Zone (rôle)', 'choix', 'vert', '', choix=ROLES),
    C('mode', 'Adresse', 'choix', 'statique', '', choix=[('statique', 'fixe'), ('dhcp', 'automatique (DHCP)'), ('aucune', 'aucune')]),
    C('adresse', 'Adresse IP fixe / masque', 'cidr', '', 'ex. 192.168.0.10/24'),
    C('passerelle', 'Passerelle', 'ip', '', 'une seule interface (en général la rouge, ou la verte sans rouge)'),
    C('membres', 'Membres (pont, agrégat) ou parent (VLAN, alias)', 'texte', '', 'ex. enp1s0 enp2s0 ; pour un VLAN : enp1s0'),
    C('vlan', 'Numéro de VLAN', 'entier', 0, '', mini=0, maxi=4094),
    C('pppoe_user', 'PPPoE : identifiant', 'texte', ''),
    C('pppoe_mdp', 'PPPoE : mot de passe', 'mdp', ''),
]
CHAMPS_ROUTE = [
    C('reseau', 'Réseau', 'cidr', '', 'ex. 192.168.20.0/24', requis=True),
    C('via', 'Passerelle', 'ip', '', requis=True),
    C('description', 'Description', 'texte', ''),
]


def interfaces_detectees():
    """Interfaces du système : [{'nom','etat','mac','adresses':[cidr], 'type'}]."""
    rc, out = run(['ip', '-j', 'address', 'show'], ro=True, timeout=10)
    res = []
    try:
        for i in json.loads(out or '[]'):
            nom = i.get('ifname', '')
            if nom == 'lo':
                continue
            res.append({'nom': nom, 'etat': (i.get('operstate') or '').lower(), 'mac': i.get('address', ''),
                        'adresses': ['%s/%s' % (a['local'], a['prefixlen']) for a in i.get('addr_info', []) if a.get('scope') == 'global'],
                        'type': (i.get('linkinfo') or {}).get('info_kind', 'ethernet')})
    except (ValueError, KeyError, TypeError):
        pass
    if not res and DRY and ROOT:  # démonstration
        res = [{'nom': 'enp1s0', 'etat': 'up', 'mac': '52:54:00:12:34:56', 'adresses': ['192.168.0.10/24'], 'type': 'ethernet'},
               {'nom': 'enp2s0', 'etat': 'up', 'mac': '52:54:00:65:43:21', 'adresses': ['82.64.10.20/24'], 'type': 'ethernet'}]
    return res


def passerelle_actuelle():
    rc, out = run(['ip', '-j', 'route', 'show', 'default'], ro=True, timeout=10)
    try:
        r = json.loads(out or '[]')
        return (r[0].get('gateway', ''), r[0].get('dev', '')) if r else ('', '')
    except ValueError:
        return ('', '')


def roles(cfg):
    """{interface: rôle} : configuration MCIE, sinon interface par défaut = rouge si passerelle, sinon tout en vert."""
    conf = {i['nom']: i.get('role', 'vert') for i in cfg['reseau'].get('interfaces', [])}
    if conf:
        return conf
    return {i['nom']: 'vert' for i in interfaces_detectees()}


def interfaces_zone(cfg, zone):
    return [n for n, r in roles(cfg).items() if r == zone]


def reseaux_zone(cfg, zone):
    """Réseaux IPv4 (CIDR) d'une zone, d'après la configuration MCIE puis les adresses détectées."""
    nets = []
    conf = {i['nom']: i for i in cfg['reseau'].get('interfaces', [])}
    det = {i['nom']: i for i in interfaces_detectees()}
    for nom, role in roles(cfg).items():
        if role != zone:
            continue
        adrs = [conf[nom]['adresse']] if nom in conf and conf[nom].get('adresse') else det.get(nom, {}).get('adresses', [])
        for a in adrs:
            try:
                n = ipaddress.ip_interface(a).network
                if n.version == 4 and str(n) not in nets:
                    nets.append(str(n))
            except ValueError:
                pass
    return nets


def ip_principale(cfg=None):
    for i in interfaces_detectees():
        for a in i['adresses']:
            if ':' not in a:
                return a.split('/')[0]
    return '127.0.0.1'


def ressources():
    """Charge, mémoire, disques, durée de fonctionnement, températures."""
    r = {}
    try:
        r['charge'] = os.getloadavg()
    except OSError:
        r['charge'] = (0, 0, 0)
    m = {}
    for l in lire('/proc/meminfo').splitlines():
        k, _, v = l.partition(':')
        m[k] = int(v.split()[0]) if v.split() else 0
    tot = m.get('MemTotal', 0) or 1
    r['mem_pct'] = int(100 * (tot - m.get('MemAvailable', tot)) / tot)
    r['mem_total'] = tot // 1024
    try:
        up = float(open('/proc/uptime').read().split()[0])
    except (OSError, ValueError):
        up = 0
    r['uptime'] = '%d j %d h %02d min' % (up // 86400, up % 86400 // 3600, up % 3600 // 60)
    disques = []
    rc, out = run(['df', '-P', '-T', '-x', 'tmpfs', '-x', 'devtmpfs', '-x', 'overlay', '-x', 'squashfs', '-x', 'efivarfs'], ro=True, timeout=10)
    for l in out.splitlines()[1:]:
        c = l.split()
        if len(c) >= 7 and c[0].startswith('/dev'):
            try:
                disques.append({'point': c[6], 'fs': c[1], 'pct': int(c[5].rstrip('%')), 'libre_go': round(int(c[4]) / 1048576, 1), 'total_go': round(int(c[2]) / 1048576, 1)})
            except ValueError:
                pass
    r['disques'] = disques
    r['cpu'] = os.cpu_count() or 1
    temps = []
    for z in sorted(os.listdir('/sys/class/thermal')) if os.path.isdir('/sys/class/thermal') else []:
        t = lire('/sys/class/thermal/%s/temp' % z).strip()
        if t.isdigit():
            temps.append(int(t) // 1000)
    r['temp'] = max(temps) if temps else None
    return r


def os_release():
    d = {}
    for l in lire('/etc/os-release').splitlines():
        k, _, v = l.partition('=')
        d[k] = v.strip('"')
    return d


def maj_disponibles():
    rc, out = run(['apt-get', '-s', '-o', 'Debug::NoLocking=1', 'upgrade'], ro=True, timeout=60)
    paquets = re.findall(r'^Inst (\S+)', out, re.M)
    secu = [l for l in out.splitlines() if l.startswith('Inst') and 'security' in l.lower()]
    return paquets, len(secu)


def journaux(unite='', lignes=200, priorite='', recherche=''):
    cmd = ['journalctl', '--no-pager', '-o', 'short-iso', '-n', str(lignes)]
    if unite:
        cmd += ['-u', unite]
    if priorite:
        cmd += ['-p', priorite]
    if recherche:
        cmd += ['-g', recherche]
    rc, out = run(cmd, ro=True, timeout=20)
    return out


def utilisation_disque(chemin='/', profondeur=1, n=25):
    """Analyseur de disque : les plus gros dossiers sous un chemin."""
    rc, out = run(['du', '-x', '-k', '--max-depth=%d' % profondeur, chemin], ro=True, timeout=120)
    lst = []
    for l in out.splitlines():
        p = l.split('\t', 1)
        if len(p) == 2 and p[0].isdigit():
            lst.append((int(p[0]), p[1]))
    lst.sort(reverse=True)
    return lst[:n]


def instant():
    return time.strftime('%Y-%m-%d %H:%M:%S')
