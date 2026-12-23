# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : génération des fichiers de configuration des services Debian 13.

Chaque générateur renvoie un « lot » :
  fichiers : [(chemin, contenu, mode)]               écrits de façon atomique (l'ancien contenu est gardé pour le retour arrière)
  pre      : [(libellé, commande, env, bloquant)]      exécutées après l'écriture, avant la vérification (a2enmod, clés…)
  verifs   : [(libellé, commande)]                     vérification de la syntaxe ; échec = retour à l'ancien contenu
  post     : [(libellé, commande, env, bloquant)]      après la vérification (dossiers, comptes, bases…)
  services : [nom]                                     activés et redémarrés
  sensible : True si une erreur peut couper l'accès au serveur (réseau, pare-feu) : application à confirmer
"""
import glob, ipaddress, os, re, secrets

from . import modules as M
from . import systeme
from .core import DRY, ROOT, P, VERSION, lire, port, run

ENTETE = '# Généré par MCIE Server %s — ne pas modifier à la main : utilisez le portail (https://IP:%d).\n'
ACME = '/var/lib/mcie-server/acme'
CERT = '/etc/ssl/mcie-server/serveur.crt'
CLE = '/etc/ssl/mcie-server/serveur.key'
VPN_IFS = ['wg0', 'tun-mcie']


def entete(cfg, c='#'):
    return (ENTETE % (VERSION, port(cfg, 'admin'))).replace('#', c, 1)


def lot(**kw):
    d = {'fichiers': [], 'pre': [], 'verifs': [], 'post': [], 'services': [], 'sensible': False, 'recharger': []}
    d.update(kw)
    return d


def R(cfg, mod):
    return cfg['modules'][mod]['reglages']


def L(cfg, mod, nom):
    return cfg['modules'][mod]['listes'].get(nom, [])


def actif(cfg, mod):
    m = cfg['modules'].get(mod, {})
    return bool(m.get('actif')) and (bool(m.get('installe')) or DRY)


def ad_pret(cfg):
    """Samba AD DC en service : mode « ad » et domaine déjà provisionné (sinon le DNS local reste celui de dnsmasq)."""
    return actif(cfg, 'annuaire') and R(cfg, 'annuaire').get('mode') == 'ad' and os.path.exists(P('/var/lib/samba/private/sam.ldb'))


def separer(texte):
    return [x for x in re.split(r'[\s,;]+', texte or '') if x]


# ------------------------------------------------------------------ zones
def zones(cfg):
    """{zone: [interfaces]} ; les tunnels VPN font partie de la zone verte."""
    z = {'vert': [], 'rouge': [], 'bleu': [], 'orange': []}
    for nom, role in systeme.roles(cfg).items():
        if role in z:
            z[role].append(nom)
    if actif(cfg, 'vpn'):
        r = R(cfg, 'vpn')
        if r.get('wireguard'):
            z['vert'].append('wg0')
        if r.get('openvpn'):
            z['vert'].append('tun-mcie')
    return z


def reseaux(cfg, zone):
    nets = systeme.reseaux_zone(cfg, zone)
    if zone == 'vert' and actif(cfg, 'vpn'):
        r = R(cfg, 'vpn')
        if r.get('wireguard') and r.get('wg_reseau'):
            nets.append(r['wg_reseau'])
        if r.get('openvpn') and r.get('ovpn_reseau'):
            nets.append(r['ovpn_reseau'])
    return nets


def confiance(cfg):
    return separer(cfg['admin'].get('reseaux_confiance', ''))


def ip_serveur(cfg):
    for i in cfg['reseau'].get('interfaces', []):
        if i.get('role') == 'vert' and i.get('adresse'):
            return i['adresse'].split('/')[0]
    return systeme.ip_principale()


def nftset(lst, guillemets=True):
    return '{ %s }' % ', '.join(('"%s"' % x) if guillemets else x for x in lst)


def v4(lst):
    out = []
    for x in lst:
        try:
            if ipaddress.ip_network(x, strict=False).version == 4:
                out.append(x)
        except ValueError:
            pass
    return out


def nom_court(cfg):
    h = cfg['serveur'].get('hostname') or ''
    return (h.split('.')[0] if h else (lire('/etc/hostname').strip().split('.')[0] or 'serveur'))


def fqdn(cfg):
    h = cfg['serveur'].get('hostname') or ''
    if h:
        return h
    d = cfg['serveur'].get('domaine') or 'local'
    return '%s.%s' % (nom_court(cfg), d)


def ports_proto(ports, proto):
    """« 80, 443 » + tcp → règle nft « meta l4proto tcp th dport { 80, 443 } » (une ou deux règles)."""
    ps = [p.replace(' ', '') for p in separer(ports)]
    if not ps:
        return []
    ens = ps[0] if len(ps) == 1 else '{ %s }' % ', '.join(ps)
    protos = ['tcp', 'udp'] if proto in ('tcp+udp', 'tous') else [proto]
    return ['meta l4proto %s th dport %s' % (pr, ens) for pr in protos]


def filtre_acces(cfg, acces, z, nets=None, confiance_aussi=False):
    """Conditions d'origine pour un accès (vert, vert+bleu, tous, reseaux) ; [] = personne.
    Les réseaux de confiance ne s'ajoutent qu'à l'administration et à SSH (jamais aux services des modules)."""
    if acces == 'tous':
        return ['']
    if acces == 'reseaux':
        n = v4(separer(nets or ''))
        return ['ip saddr %s ' % nftset(n, False)] if n else []
    ifs = list(z['vert'])
    if acces == 'vert+bleu':
        ifs += z['bleu']
    out = ['iifname %s ' % nftset(ifs)] if ifs else []
    c = v4(confiance(cfg)) if confiance_aussi else []
    if c:
        out.append('ip saddr %s ' % nftset(c, False))
    return out


# ------------------------------------------------------------------ système de base
def gen_systeme(cfg):
    s = cfg['serveur']
    b = lot()
    h = s.get('hostname')
    if h:
        court = h.split('.')[0]
        b['fichiers'].append(('/etc/hostname', court + '\n', 0o644))
        hosts = lire('/etc/hosts')
        hosts = re.sub(r'# MCIE début\n.*?# MCIE fin\n', '', hosts, flags=re.S)
        hosts = re.sub(r'^127\.0\.1\.1\s.*\n?', '', hosts, flags=re.M)
        bloc = '# MCIE début\n%s\t%s %s\n# MCIE fin\n' % (ip_serveur(cfg), h, court)
        b['fichiers'].append(('/etc/hosts', (hosts.rstrip('\n') + '\n' if hosts.strip() else '127.0.0.1\tlocalhost\n') + bloc, 0o644))
        b['post'].append(('nom du serveur', ['hostnamectl', 'set-hostname', court], None, False))
    if s.get('fuseau'):
        b['post'].append(('fuseau horaire', ['timedatectl', 'set-timezone', s['fuseau']], None, False))
    # Résolveur : le DNS local (dnsmasq ou Samba AD) s'il est actif, sinon les DNS amont
    if not os.path.islink(P('/etc/resolv.conf')) or DRY:
        ns = []
        if (actif(cfg, 'dhcpdns') and R(cfg, 'dhcpdns').get('dns')) or ad_pret(cfg):
            ns = ['127.0.0.1']
        ns += [x for x in separer(s.get('dns_amont', '')) if x not in ns]
        dom = s.get('domaine') or ''
        txt = entete(cfg) + ('search %s\n' % dom if dom else '') + ''.join('nameserver %s\n' % n for n in ns[:3])
        if ns:
            b['fichiers'].append(('/etc/resolv.conf', txt, 0o644))
    # SSH
    racine = {'oui': 'yes', 'cle': 'prohibit-password', 'non': 'no'}.get(s.get('ssh_root', 'oui'), 'yes')
    b['fichiers'].append(('/etc/ssh/sshd_config.d/50-mcie.conf', entete(cfg) +
                          'Port %d\nPermitRootLogin %s\nPasswordAuthentication %s\nKbdInteractiveAuthentication no\n'
                          'X11Forwarding no\nMaxAuthTries 4\nLoginGraceTime 30\nClientAliveInterval 300\n' % (
                              int(s.get('ssh_port') or 22), racine, 'yes' if s.get('ssh_mdp', True) else 'no'), 0o644))
    b['verifs'].append(('sshd -t', ['sshd', '-t']))
    b['recharger'].append('ssh')
    # Routage : passerelle ou VPN
    routage = (actif(cfg, 'parefeu') and R(cfg, 'parefeu').get('passerelle')) or actif(cfg, 'vpn')
    b['fichiers'].append(('/etc/sysctl.d/60-mcie.conf', entete(cfg) +
                          'net.ipv4.ip_forward = %d\nnet.ipv6.conf.all.forwarding = %d\n'
                          'net.ipv4.conf.all.rp_filter = 2\nnet.ipv4.tcp_syncookies = 1\n'
                          'net.ipv4.conf.all.accept_redirects = 0\nnet.ipv6.conf.all.accept_redirects = 0\n'
                          'net.ipv4.conf.all.send_redirects = 0\n' % (1 if routage else 0, 1 if routage else 0), 0o644))
    b['post'].append(('sysctl', ['sysctl', '--system'], None, False))
    b['fichiers'].append(('/etc/systemd/journald.conf.d/60-mcie.conf', entete(cfg) +
                          '[Journal]\nStorage=persistent\nSystemMaxUse=%dM\nMaxRetentionSec=3month\n' % int(s.get('journal_max_mo') or 1000), 0o644))
    b['recharger'].append('systemd-journald')
    return b


# ------------------------------------------------------------------ réseau (/etc/network/interfaces)
def gen_reseau(cfg):
    b = lot(sensible=True)
    if not cfg['reseau'].get('appliquer_reseau'):
        return b
    ifs = cfg['reseau'].get('interfaces', [])
    lignes = [entete(cfg), 'source /etc/network/interfaces.d/*\n', 'auto lo', 'iface lo inet loopback', '']
    membres = set()
    for i in ifs:
        if i.get('type') in ('pont', 'bond'):
            membres.update(separer(i.get('membres')))
    passerelle_donnee = False
    for i in ifs:
        n, t, mode = i['nom'], i.get('type', 'ethernet'), i.get('mode', 'statique')
        if t == 'pppoe':
            continue
        if t == 'alias':
            parent = (separer(i.get('membres')) or [n.split(':')[0]])[0]
            if i.get('adresse'):
                lignes += ['iface %s inet static' % parent, '\taddress %s' % i['adresse'], '']
            continue
        fam = 'static' if mode == 'statique' and i.get('adresse') else ('dhcp' if mode == 'dhcp' else 'manual')
        lignes += ['auto %s' % n if n not in membres else 'allow-hotplug %s' % n, 'iface %s inet %s' % (n, 'manual' if n in membres else fam)]
        if n not in membres and fam == 'static':
            lignes.append('\taddress %s' % i['adresse'])
            if i.get('passerelle') and not passerelle_donnee:
                lignes.append('\tgateway %s' % i['passerelle'])
                passerelle_donnee = True
        if t == 'vlan':
            lignes.append('\tvlan-raw-device %s' % ((separer(i.get('membres')) or [n.split('.')[0]])[0]))
        if t == 'pont':
            lignes += ['\tbridge_ports %s' % (' '.join(separer(i.get('membres'))) or 'none'), '\tbridge_stp off', '\tbridge_fd 0']
        if t == 'bond':
            lignes += ['\tbond-slaves %s' % ' '.join(separer(i.get('membres'))), '\tbond-mode active-backup', '\tbond-miimon 100']
        lignes.append('')
    for r in cfg['reseau'].get('routes', []):
        lignes.append('up ip route replace %s via %s || true' % (r['reseau'], r['via']))
    # PPPoE (modem ADSL/VDSL en mode pont) : interface ppp0, zone rouge
    for i in ifs:
        if i.get('type') == 'pppoe':
            parent = (separer(i.get('membres')) or ['eth0'])[0]
            lignes += ['auto mcie-dsl', 'iface mcie-dsl inet ppp', '\tpre-up /sbin/ip link set dev %s up' % parent, '\tprovider mcie-dsl', '']
            b['fichiers'].append(('/etc/ppp/peers/mcie-dsl', entete(cfg) + 'user "%s"\nplugin pppoe.so %s\nnoipdefault\nusepeerdns\ndefaultroute\n'
                                  'replacedefaultroute\nhide-password\npersist\nnoauth\nmtu 1492\n' % (i.get('pppoe_user', ''), parent), 0o640))
            b['fichiers'].append(('/etc/ppp/chap-secrets', '"%s" * "%s"\n' % (i.get('pppoe_user', ''), i.get('pppoe_mdp', '')), 0o600))
            b['fichiers'].append(('/etc/ppp/pap-secrets', '"%s" * "%s"\n' % (i.get('pppoe_user', ''), i.get('pppoe_mdp', '')), 0o600))
    # routes statiques : rattachées à la première interface statique
    routes = cfg['reseau'].get('routes', [])
    if routes:
        txt = '\n'.join(lignes)
        bloc = ''.join('\tup ip route replace %s via %s || true\n' % (r['reseau'], r['via']) for r in routes)
        txt = re.sub(r'up ip route replace .*\n', '', txt)
        txt = re.sub(r'(iface \S+ inet static\n(?:\t.*\n)*)', lambda m: m.group(1) + bloc, txt, count=1)
        lignes = [txt]
    b['fichiers'].append(('/etc/network/interfaces', '\n'.join(lignes).rstrip('\n') + '\n', 0o644))
    b['post'].append(('redémarrage du réseau', ['systemctl', 'restart', 'networking'], None, True))
    return b


# ------------------------------------------------------------------ pare-feu nftables
def gen_parefeu(cfg):
    b = lot(sensible=True, services=['nftables'])
    if not actif(cfg, 'parefeu'):
        b['fichiers'].append(('/etc/nftables.conf', '#!/usr/sbin/nft -f\n' + entete(cfg) + '# Pare-feu MCIE désactivé : tout est autorisé.\nflush ruleset\n', 0o755))
        b['verifs'].append(('nft -c', ['nft', '-c', '-f', '/etc/nftables.conf']))
        return b
    r = R(cfg, 'parefeu')
    z = zones(cfg)
    s = cfg['serveur']
    adm = port(cfg, 'admin')
    sshp = int(s.get('ssh_port') or 22)
    ips_inline = actif(cfg, 'ips') and R(cfg, 'ips').get('mode') == 'ips'
    ACC = 'queue num 0 bypass' if ips_inline else 'accept'
    bouclier = actif(cfg, 'bouclier')
    o = ['#!/usr/sbin/nft -f', entete(cfg).rstrip(), 'flush ruleset', '', 'table inet mcie {']
    vert = v4(reseaux(cfg, 'vert'))
    o += ['\tset vert4 {', '\t\ttype ipv4_addr; flags interval;'] + (['\t\telements = %s' % nftset(vert, False)] if vert else []) + ['\t}']
    c = v4(confiance(cfg))
    o += ['\tset confiance4 {', '\t\ttype ipv4_addr; flags interval;'] + (['\t\telements = %s' % nftset(c, False)] if c else []) + ['\t}']
    if bouclier:
        exc = v4([e['reseau'] for e in L(cfg, 'bouclier', 'exceptions')]) + c
        o += ['\tset bouclier4 {', '\t\ttype ipv4_addr; flags interval; auto-merge;', '\t}',
              '\tset bouclier_ok4 {', '\t\ttype ipv4_addr; flags interval; auto-merge;'] + (['\t\telements = %s' % nftset(exc, False)] if exc else []) + ['\t}']
    # ---- entrée
    o += ['', '\tchain input {', '\t\ttype filter hook input priority filter; policy drop;',
          '\t\tct state established,related accept', '\t\tct state invalid drop', '\t\tiif "lo" accept']
    if bouclier:
        o.append('\t\tip saddr @bouclier4 ip saddr != @bouclier_ok4 counter drop comment "bouclier anti-menaces"')
    o += ['\t\tmeta l4proto ipv6-icmp accept', '\t\tudp dport 68 accept comment "client DHCP"', '\t\tudp dport 546 accept comment "client DHCPv6"']
    if z['rouge'] and not r.get('ping'):
        o.append('\t\ticmp type echo-request iifname %s drop' % nftset(z['rouge']))
    o.append('\t\ticmp type { echo-request, destination-unreachable, time-exceeded, parameter-problem } limit rate 20/second accept')
    # administration et SSH : réseaux de confiance et zone verte (jamais coupés)
    for cond in filtre_acces(cfg, 'vert', z, confiance_aussi=True):
        o.append('\t\t%stcp dport %d accept comment "MCIE Server Administration"' % (cond, adm))
        if r.get('limite_ssh'):
            o.append('\t\t%stcp dport %d ct state new limit rate over 10/minute burst 20 packets drop comment "SSH : anti force brute"' % (cond, sshp))
        o.append('\t\t%stcp dport %d accept comment "SSH"' % (cond, sshp))
    if actif(cfg, 'conteneurs'):
        o.append('\t\tiifname "podman*" meta l4proto { tcp, udp } th dport { 53, 10050 } accept comment "conteneurs (Podman) vers ce serveur : DNS, agent Zabbix"')
    # ports des modules actifs
    for m in M.CATALOGUE:
        if not actif(cfg, m['cle']):
            continue
        for p, proto, lib, acces in M.ports(m, R(cfg, m['cle'])):
            for cond in filtre_acces(cfg, acces, z):
                for pp in ports_proto(p, proto):
                    o.append('\t\t%s%s accept comment "%s : %s"' % (cond, pp, m['titre'].replace('"', ''), lib.replace('"', '')))
    if actif(cfg, 'proxy') and R(cfg, 'proxy').get('transparent'):
        for cond in filtre_acces(cfg, 'vert+bleu', z):
            o.append('\t\t%stcp dport 3129 accept comment "proxy transparent"' % cond)
    for x in L(cfg, 'parefeu', 'ouverts'):
        for cond in filtre_acces(cfg, x.get('acces', 'vert'), z, x.get('reseaux')):
            for pp in ports_proto(x['ports'], x.get('proto', 'tcp')):
                o.append('\t\t%s%s accept comment "%s"' % (cond, pp, x['nom']))
    if r.get('journal'):
        o.append('\t\tlimit rate 5/second log prefix "MCIE-REFUS-ENTREE " level info')
    o.append('\t}')
    # ---- traversée (routage)
    o += ['', '\tchain forward {', '\t\ttype filter hook forward priority filter; policy drop;']
    if bouclier:
        o += ['\t\tip saddr @bouclier4 ip saddr != @bouclier_ok4 counter drop comment "bouclier anti-menaces"',
              '\t\tip daddr @bouclier4 ip daddr != @bouclier_ok4 counter drop comment "bouclier anti-menaces"']
    for d in L(cfg, 'parefeu', 'debits'):
        o.append('\t\tip daddr %s limit rate over %d kbytes/second drop comment "débit : %s"' % (d['reseau'], int(d.get('mbits') or 1) * 125, d['nom']))
    o += ['\t\tct state established,related %s' % ACC, '\t\tct state invalid drop']
    for x in L(cfg, 'parefeu', 'regles'):
        verdict = {'accepter': ACC, 'rejeter': 'reject', 'abandonner': 'drop'}[x.get('action', 'accepter')]
        cond = ''
        for sens, champ in (('iifname', 'source'), ('oifname', 'destination')):
            v = (x.get(champ) or '').strip()
            if v in z:
                if not z[v]:
                    cond = None
                    break
                cond += '%s %s ' % (sens, nftset(z[v]))
            elif v:
                cond += 'ip %s %s ' % ('saddr' if champ == 'source' else 'daddr', v)
        if cond is None:
            continue
        pr = x.get('proto', 'tous')
        if pr == 'icmp':
            o.append('\t\t%sip protocol icmp %s comment "%s"' % (cond, verdict, x['nom']))
        elif pr == 'tous' or not x.get('ports'):
            o.append('\t\t%s%s%s comment "%s"' % (cond, '' if pr == 'tous' else 'meta l4proto %s ' % pr.replace('tcp+udp', '{ tcp, udp }'), verdict, x['nom']))
        else:
            for pp in ports_proto(x['ports'], pr):
                o.append('\t\t%s%s %s comment "%s"' % (cond, pp, verdict, x['nom']))
    if actif(cfg, 'conteneurs'):
        o += ['\t\tiifname "podman*" %s comment "conteneurs : sortie (téléchargements, mises à jour)"' % ACC,
              '\t\toifname "podman*" ct status dnat %s comment "conteneurs : ports publiés"' % ACC]
    if z['vert']:
        o.append('\t\tiifname %s %s comment "vert : partout"' % (nftset(z['vert']), ACC))
    if z['bleu']:
        if r.get('bleu_internet'):
            if z['rouge']:
                o.append('\t\tiifname %s oifname %s %s comment "bleu : Internet seulement"' % (nftset(z['bleu']), nftset(z['rouge']), ACC))
        else:
            o.append('\t\tiifname %s %s comment "bleu : partout"' % (nftset(z['bleu']), ACC))
    if z['orange']:
        if z['rouge']:
            o.append('\t\tiifname %s oifname %s %s comment "orange : Internet"' % (nftset(z['orange']), nftset(z['rouge']), ACC))
        if r.get('orange_vers_vert') and z['vert']:
            o.append('\t\tiifname %s oifname %s %s comment "orange : vert"' % (nftset(z['orange']), nftset(z['vert']), ACC))
    if L(cfg, 'parefeu', 'redirections'):
        o.append('\t\tct status dnat %s comment "redirections de ports"' % ACC)
    if r.get('journal'):
        o.append('\t\tlimit rate 5/second log prefix "MCIE-REFUS-ROUTAGE " level info')
    o += ['\t}', '', '\tchain output {', '\t\ttype filter hook output priority filter; policy accept;']
    if bouclier:
        o.append('\t\tip daddr @bouclier4 ip daddr != @bouclier_ok4 counter reject comment "bouclier anti-menaces"')
    o.append('\t}')
    # ---- NAT
    o += ['', '\tchain prerouting {', '\t\ttype nat hook prerouting priority dstnat; policy accept;']
    for x in L(cfg, 'parefeu', 'redirections'):
        src = ('ip saddr %s ' % nftset(v4(separer(x.get('source'))), False)) if v4(separer(x.get('source'))) else ''
        dans = ('iifname %s ' % nftset(z['rouge'])) if z['rouge'] else ''
        pint = (x.get('port_int') or x['port_ext']).replace(' ', '')
        for pp in ports_proto(x['port_ext'], x.get('proto', 'tcp')):
            # même plage de ports : « dnat ip to ADRESSE » garde le port d'origine
            cible = x['ip'] if pint == x['port_ext'].replace(' ', '') and '-' in pint else '%s:%s' % (x['ip'], pint)
            o.append('\t\t%s%s%s dnat ip to %s comment "%s"' % (dans, src, pp, cible, x['nom']))
    if actif(cfg, 'proxy') and R(cfg, 'proxy').get('transparent'):
        ifs = z['vert'] + z['bleu']
        if ifs and vert:
            o.append('\t\tiifname %s ip daddr != @vert4 tcp dport 80 redirect to :3129 comment "proxy transparent"' % nftset([i for i in ifs if i not in VPN_IFS] or ifs))
    o += ['\t}', '', '\tchain postrouting {', '\t\ttype nat hook postrouting priority srcnat; policy accept;']
    if z['rouge'] and (r.get('passerelle') or actif(cfg, 'vpn')):
        o.append('\t\toifname %s masquerade comment "NAT : partage de la connexion Internet"' % nftset(z['rouge']))
    o += ['\t}', '}', '', '# Bouclier anti-menaces : adresses chargées chaque jour par mcie-bouclier (aucun fichier : aucune adresse)',
          'include "/var/lib/mcie-server/bouclier*.nft"' if bouclier else '', '']
    b['fichiers'].append(('/etc/nftables.conf', '\n'.join(o), 0o755))
    b['verifs'].append(('nft -c (syntaxe du pare-feu)', ['nft', '-c', '-f', '/etc/nftables.conf']))
    return b


# ------------------------------------------------------------------ DNS et DHCP (dnsmasq)
def gen_dhcpdns(cfg):
    r = R(cfg, 'dhcpdns')
    b = lot(services=['dnsmasq'])
    z = zones(cfg)
    ad = ad_pret(cfg)
    dom = r.get('domaine_local') or cfg['serveur'].get('domaine') or 'lan'
    o = [entete(cfg).rstrip(), 'domain-needed', 'bogus-priv', 'no-resolv', 'bind-dynamic', 'dhcp-authoritative', 'log-facility=/var/log/dnsmasq.log']
    ifs = [i for i in z['vert'] + z['bleu']] or ['lo']
    o += ['interface=%s' % i for i in ifs]
    if not r.get('dns') or ad:
        o.append('port=0  # DNS désactivé%s' % (' : Samba AD est le DNS du domaine' if ad else ''))
    else:
        o += ['cache-size=%d' % int(r.get('cache') or 0), 'domain=%s' % dom, 'local=/%s/' % dom, 'expand-hosts']
        for t in L(cfg, 'dhcpdns', 'transferts'):
            o.append('server=/%s/%s' % (t['domaine'], t['serveur']))
        for srv in separer(cfg['serveur'].get('dns_amont', '')):
            if srv not in ('127.0.0.1', '::1'):
                o.append('server=%s' % srv)
        if r.get('dnssec'):
            o += ['conf-file=/usr/share/dnsmasq-base/trust-anchors.conf', 'dnssec']
        for h in L(cfg, 'dhcpdns', 'hotes'):
            n = h['nom']
            o.append('host-record=%s,%s' % ((n if '.' in n else '%s,%s.%s' % (n, n, dom)), h['ip']))
        if r.get('bloquer_pub'):
            o.append('addn-hosts=/var/lib/mcie-server/pub.hosts')
            b['fichiers'].append(('/usr/local/sbin/mcie-pub', SCRIPT_PUB, 0o755))
            b['fichiers'] += minuteur('mcie-pub', 'Liste de blocage publicitaire (DNS)', '/usr/local/sbin/mcie-pub', '*-*-* 05:10:00')
            b['post'].append(('liste publicitaire', ['systemctl', 'enable', '--now', 'mcie-pub.timer'], None, False))
            if not os.path.exists(P('/var/lib/mcie-server/pub.hosts')):
                b['fichiers'].append(('/var/lib/mcie-server/pub.hosts', '# vide : rempli chaque nuit par mcie-pub\n', 0o644))
        if actif(cfg, 'proxy') and R(cfg, 'proxy').get('safesearch'):
            o += ['# recherche sécurisée', 'address=/www.google.com/www.google.fr/216.239.38.120', 'address=/www.bing.com/204.79.197.220',
                  'address=/www.youtube.com/m.youtube.com/youtube.googleapis.com/216.239.38.120']
    srv_ip = ip_serveur(cfg)
    for p in L(cfg, 'dhcpdns', 'plages'):
        tag = re.sub(r'[^A-Za-z0-9_]', '_', p['interface'])
        o.append('dhcp-range=set:%s,%s,%s,%dh' % (tag, p['debut'], p['fin'], int(p.get('bail') or 24)))
        gw = p.get('passerelle') or (srv_ip if R(cfg, 'parefeu').get('passerelle') else '')
        if gw:
            o.append('dhcp-option=tag:%s,option:router,%s' % (tag, gw))
        dns = separer(p.get('dns')) or [srv_ip]
        o.append('dhcp-option=tag:%s,option:dns-server,%s' % (tag, ','.join(dns)))
        o.append('dhcp-option=tag:%s,option:domain-name,%s' % (tag, dom))
        if actif(cfg, 'ntp') and R(cfg, 'ntp').get('serveur_lan'):
            o.append('dhcp-option=tag:%s,option:ntp-server,%s' % (tag, srv_ip))
    for x in L(cfg, 'dhcpdns', 'reservations'):
        o.append('dhcp-host=%s,%s,%s' % (x['mac'], x['ip'], x['nom']))
    if r.get('pxe'):
        o += ['enable-tftp', 'tftp-root=/srv/tftp', 'dhcp-boot=%s' % (r.get('pxe_fichier') or 'pxelinux.0')]
        b['post'].append(('dossier TFTP', ['install', '-d', '-m', '755', '/srv/tftp'], None, False))
    b['fichiers'].append(('/etc/dnsmasq.d/mcie.conf', '\n'.join(o) + '\n', 0o644))
    b['verifs'].append(('dnsmasq --test', ['dnsmasq', '--test', '-C', '/etc/dnsmasq.d/mcie.conf']))
    return b


SCRIPT_PUB = r'''#!/bin/sh
# MCIE Server — liste de blocage publicitaire pour le DNS local (dnsmasq). Lancé chaque nuit (mcie-pub.timer).
set -u
DEST=/var/lib/mcie-server/pub.hosts
T=$(mktemp)
if curl -fsSL --max-time 120 https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts -o "$T"; then
	grep -E '^0\.0\.0\.0[[:space:]]+[a-z0-9]' "$T" | grep -v ' 0\.0\.0\.0$' > "$DEST.nouveau" && mv "$DEST.nouveau" "$DEST"
	systemctl reload-or-restart dnsmasq
	logger -t mcie-pub "liste chargée : $(wc -l < "$DEST") domaines"
else
	logger -t mcie-pub "liste injoignable, ancienne liste conservée"
fi
rm -f "$T"
'''


def minuteur(nom, desc, cmd, quand, apres='network-online.target'):
    return [('/etc/systemd/system/%s.service' % nom, '[Unit]\nDescription=MCIE Server : %s\nAfter=%s\nWants=%s\n\n[Service]\nType=oneshot\nExecStart=%s\n'
             % (desc, apres, apres, cmd), 0o644),
            ('/etc/systemd/system/%s.timer' % nom, '[Unit]\nDescription=MCIE Server : %s (planification)\n\n[Timer]\nOnCalendar=%s\nPersistent=true\n'
             'RandomizedDelaySec=120\n\n[Install]\nWantedBy=timers.target\n' % (desc, quand), 0o644)]


def heure_cal(h, defaut='02:30'):
    m = re.match(r'^(\d{1,2}):(\d{2})$', (h or '').strip())
    return '%02d:%s:00' % (int(m.group(1)) % 24, m.group(2)) if m else defaut + ':00'


# ------------------------------------------------------------------ annuaire et partages Samba
def gen_partages(cfg):
    """smb.conf (comptes locaux ou membre d'un AD distant) + /etc/samba/mcie-partages.conf (partages, tous modes)."""
    b = lot()
    rp = R(cfg, 'partages')
    ra = R(cfg, 'annuaire') if actif(cfg, 'annuaire') else {'mode': 'local'}
    mode = ra.get('mode', 'local')
    if mode == 'ad' and not ad_pret(cfg):
        mode = 'local'  # domaine pas encore créé : Samba autonome en attendant
    z = zones(cfg)
    imprimantes = actif(cfg, 'impression') and R(cfg, 'impression').get('partager')
    if mode != 'ad':
        g = ['[global]', '\tserver string = MCIE Server %s' % VERSION, '\tnetbios name = %s' % nom_court(cfg).upper()[:15],
             '\tserver min protocol = %s' % rp.get('smb_min', 'SMB2_10'), '\tserver smb encrypt = %s' % rp.get('chiffrement', 'if_required'),
             '\tlog file = /var/log/samba/log.%m', '\tmax log size = 1000', '\tlogging = file', '\tpanic action = /usr/share/samba/panic-action %d',
             '\tunix password sync = yes', '\tpam password change = yes', '\tmap to guest = Bad User', '\tusershare allow guests = no']
        ifs = [i for i in z['vert'] + z['bleu'] if i not in VPN_IFS]
        if ifs:
            g += ['\tinterfaces = lo %s' % ' '.join(ifs), '\tbind interfaces only = yes']
        if mode == 'distant' and ra.get('realm'):
            wg = (ra.get('netbios') or ra['realm'].split('.')[0]).upper()
            g += ['\tsecurity = ADS', '\trealm = %s' % ra['realm'].upper(), '\tworkgroup = %s' % wg,
                  '\tidmap config * : backend = tdb', '\tidmap config * : range = 3000-7999',
                  '\tidmap config %s : backend = rid' % wg, '\tidmap config %s : range = 10000-999999' % wg,
                  '\twinbind use default domain = yes', '\twinbind enum users = yes', '\twinbind enum groups = yes',
                  '\ttemplate homedir = /home/%U', '\ttemplate shell = /bin/bash']
        else:
            g += ['\tworkgroup = %s' % (rp.get('workgroup') or 'MCIE').upper(), '\tserver role = standalone server',
                  '\tsecurity = user', '\tpassdb backend = tdbsam', '\tobey pam restrictions = yes']
        if rp.get('macos'):
            g += ['\tvfs objects = fruit streams_xattr', '\tfruit:metadata = stream', '\tfruit:model = MacSamba',
                  '\tfruit:posix_rename = yes', '\tfruit:veto_appledouble = no', '\tfruit:wipe_intentionally_left_blank_rfork = yes',
                  '\tfruit:delete_empty_adfiles = yes']
        if imprimantes:
            g += ['\tprinting = cups', '\tprintcap name = cups', '\tload printers = yes']
        else:
            g += ['\tload printers = no', '\tprinting = bsd', '\tprintcap name = /dev/null', '\tdisable spoolss = yes']
        g += ['', '\tinclude = /etc/samba/mcie-partages.conf']
        b['fichiers'].append(('/etc/samba/smb.conf', entete(cfg) + '\n'.join(g) + '\n', 0o644))
    else:
        smb = lire('/etc/samba/smb.conf')
        if smb and 'mcie-partages.conf' not in smb:
            b['fichiers'].append(('/etc/samba/smb.conf', smb.rstrip('\n') + '\n\n# MCIE Server : partages\ninclude = /etc/samba/mcie-partages.conf\n', 0o644))
    s = [entete(cfg).rstrip()]
    if rp.get('homes'):
        s += ['[homes]', '\tcomment = Dossier personnel', '\tbrowseable = no', '\tread only = no', '\tvalid users = %S',
              '\tcreate mask = 0600', '\tdirectory mask = 0700', '']
    if imprimantes:
        s += ['[printers]', '\tcomment = Imprimantes', '\tpath = /var/spool/samba', '\tprintable = yes', '\tbrowseable = no',
              '\tguest ok = no', '\tread only = yes', '\tcreate mask = 0700', '']
    for p in L(cfg, 'partages', 'partages'):
        chemin = p.get('chemin') or '/srv/partages/%s' % p['nom']
        grp = (p.get('groupe') or '').strip().lstrip('@')
        ecr = separer(p.get('ecriture')) or (['@' + grp] if grp else [])
        lec = separer(p.get('lecture'))
        s += ['[%s]' % p['nom'], '\tcomment = %s' % (p.get('description') or p['nom']), '\tpath = %s' % chemin,
              '\tbrowseable = %s' % ('yes' if p.get('visible', True) else 'no'), '\tread only = %s' % ('no' if ecr or not lec else 'yes')]
        if p.get('invite'):
            s += ['\tguest ok = yes']
        elif ecr or lec:
            s.append('\tvalid users = %s' % ', '.join(ecr + lec))
        if ecr:
            s.append('\twrite list = %s' % ', '.join(ecr))
        if lec:
            s.append('\tread list = %s' % ', '.join(lec))
        if grp:
            s.append('\tforce group = %s' % grp)
        s += ['\tcreate mask = 0660', '\tdirectory mask = 2770', '\tinherit acls = yes']
        vfs = []
        if p.get('corbeille', True):
            vfs.append('recycle')
            s += ['\trecycle:repository = .corbeille/%U', '\trecycle:keeptree = yes', '\trecycle:versions = yes',
                  '\trecycle:touch = yes', '\trecycle:exclude = *.tmp,~$*,*.TMP', '\trecycle:exclude_dir = .corbeille,tmp']
        if p.get('versions'):
            vfs.append('shadow_copy2')
            s += ['\tshadow:snapdir = .snapshots', '\tshadow:sort = desc', '\tshadow:format = @GMT-%Y.%m.%d-%H.%M.%S']
        if rp.get('macos'):
            vfs += ['fruit', 'streams_xattr']
        if vfs:
            s.append('\tvfs objects = %s' % ' '.join(vfs))
        s.append('')
        b['post'].append(('dossier %s' % chemin, ['install', '-d', '-m', '2770', chemin], None, False))
        if grp:
            b['post'].append(('groupe de %s' % chemin, ['chgrp', grp, chemin], None, False))
        if p.get('invite'):
            b['post'].append(('accès invité %s' % chemin, ['chmod', '2777', chemin], None, False))
    b['fichiers'].append(('/etc/samba/mcie-partages.conf', '\n'.join(s) + '\n', 0o644))
    b['verifs'].append(('testparm (syntaxe Samba)', ['testparm', '-s', '--suppress-prompt', '/etc/samba/smb.conf']))
    b['services'] = ['samba-ad-dc'] if mode == 'ad' else (['smbd', 'winbind'] if mode == 'distant' and ra.get('realm') else ['smbd'])
    b['recharger'] = list(b['services'])
    b['services'] = []
    return b


def gen_annuaire(cfg):
    """Annuaire : les comptes sont gérés par la page Utilisateurs ; ici, Kerberos et NSS pour AD."""
    r = R(cfg, 'annuaire')
    b = lot()
    if r.get('mode') in ('ad', 'distant') and r.get('realm'):
        realm = r['realm'].upper()
        b['fichiers'].append(('/etc/krb5.conf', entete(cfg) + '[libdefaults]\n\tdefault_realm = %s\n\tdns_lookup_realm = false\n'
                              '\tdns_lookup_kdc = true\n\trdns = false\n' % realm, 0o644))
        nss = lire('/etc/nsswitch.conf')
        if nss and 'winbind' not in nss:
            nss = re.sub(r'^(passwd:\s+.*)$', r'\1 winbind', nss, flags=re.M)
            nss = re.sub(r'^(group:\s+.*)$', r'\1 winbind', nss, flags=re.M)
            b['fichiers'].append(('/etc/nsswitch.conf', nss, 0o644))
    if ad_pret(cfg):
        b['services'] = ['samba-ad-dc']
    if r.get('mode') == 'local' and not actif(cfg, 'partages'):
        b['fichiers'] += gen_partages(cfg)['fichiers']
        b['services'] = ['smbd']
    return b


# ------------------------------------------------------------------ VPN
def cle_wg(nom):
    """Clés WireGuard (privée, publique) gardées dans /etc/mcie-server/vpn/ ; créées au besoin."""
    d = P('/etc/mcie-server/vpn')
    os.makedirs(d, mode=0o700, exist_ok=True)
    fp = os.path.join(d, 'wg-%s.key' % nom)
    if not os.path.exists(fp):
        if DRY:
            import base64
            priv = base64.b64encode(secrets.token_bytes(32)).decode()
        else:
            rc, priv = run(['wg', 'genkey'], ro=True)
            if rc != 0:
                raise RuntimeError('wg genkey impossible (paquet wireguard-tools installé ?) : ' + priv)
        fd = os.open(fp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write(priv.strip() + '\n')
    priv = open(fp).read().strip()
    if DRY:
        import base64, hashlib
        pub = base64.b64encode(hashlib.sha256(priv.encode()).digest()).decode()
    else:
        rc, pub = run(['wg', 'pubkey'], inp=priv + '\n', ro=True)
        pub = pub.strip()
    return priv, pub


def wg_serveur_ip(cfg):
    n = ipaddress.ip_network(R(cfg, 'vpn')['wg_reseau'], strict=False)
    return str(next(n.hosts()))


def vpn_reseaux_pousses(cfg):
    r = R(cfg, 'vpn')
    return v4(separer(r.get('reseaux'))) or v4(systeme.reseaux_zone(cfg, 'vert'))


def point_acces(cfg):
    return R(cfg, 'vpn').get('point_acces') or fqdn(cfg)


def wg_client(cfg, pair):
    """Configuration WireGuard à importer sur le poste (ou le site distant)."""
    r = R(cfg, 'vpn')
    priv, _ = cle_wg(pair['nom'])
    _, spub = cle_wg('serveur')
    if r.get('tout_le_trafic') and pair.get('type') != 'site':
        permis = ['0.0.0.0/0']
    else:
        permis = [r['wg_reseau']] + vpn_reseaux_pousses(cfg)
    dns = separer(r.get('dns')) or [wg_serveur_ip(cfg)]
    return ('# MCIE Server — WireGuard : %s\n[Interface]\nPrivateKey = %s\nAddress = %s/32\n%s\n[Peer]\n# %s\nPublicKey = %s\n'
            'Endpoint = %s:%d\nAllowedIPs = %s\nPersistentKeepalive = 25\n') % (
        pair['nom'], priv, pair.get('ip', ''), ('DNS = %s\n' % ', '.join(dns)) if pair.get('type') != 'site' else '',
        fqdn(cfg), spub, point_acces(cfg), int(r.get('wg_port') or 51820), ', '.join(permis))


def gen_vpn(cfg):
    r = R(cfg, 'vpn')
    b = lot()
    if r.get('wireguard'):
        _, spub = cle_wg('serveur')
        n = ipaddress.ip_network(r['wg_reseau'], strict=False)
        o = [entete(cfg).rstrip(), '[Interface]', 'Address = %s/%d' % (wg_serveur_ip(cfg), n.prefixlen),
             'ListenPort = %d' % int(r.get('wg_port') or 51820), 'PostUp = wg set %i private-key /etc/mcie-server/vpn/wg-serveur.key',
             '# clé publique du serveur : %s' % spub, '']
        for p in L(cfg, 'vpn', 'pairs'):
            pub = (p.get('cle_publique') or '').strip() or cle_wg(p['nom'])[1]
            permis = ['%s/32' % p['ip']] if p.get('ip') else []
            permis += v4(separer(p.get('reseaux_distants')))
            o += ['[Peer]', '# %s (%s)' % (p['nom'], p.get('type', 'poste')), 'PublicKey = %s' % pub, 'AllowedIPs = %s' % ', '.join(permis)]
            if p.get('point_distant'):
                ep = p['point_distant'] if ':' in p['point_distant'] else '%s:%d' % (p['point_distant'], int(r.get('wg_port') or 51820))
                o += ['Endpoint = %s' % ep, 'PersistentKeepalive = 25']
            o.append('')
        b['fichiers'].append(('/etc/wireguard/wg0.conf', '\n'.join(o), 0o600))
        b['verifs'].append(('wg-quick strip', ['wg-quick', 'strip', '/etc/wireguard/wg0.conf']))
        b['services'].append('wg-quick@wg0')
    if r.get('openvpn'):
        pki = '/etc/openvpn/mcie-pki'
        env = {'EASYRSA_PKI': pki, 'EASYRSA_BATCH': '1', 'EASYRSA_REQ_CN': 'MCIE Server CA %s' % nom_court(cfg)}
        er = '/usr/share/easy-rsa/easyrsa'
        if not os.path.exists(P(pki + '/ca.crt')):
            b['pre'] += [('PKI OpenVPN : initialisation', [er, 'init-pki'], env, True),
                         ('PKI OpenVPN : autorité de certification', [er, 'build-ca', 'nopass'], env, True),
                         ('PKI OpenVPN : certificat du serveur', [er, 'build-server-full', 'serveur', 'nopass'], env, True),
                         ('PKI OpenVPN : liste de révocation', [er, 'gen-crl'], env, True),
                         ('PKI OpenVPN : clé tls-crypt', ['openvpn', '--genkey', 'secret', pki + '/tc.key'], None, True)]
        for c in L(cfg, 'vpn', 'clients_ovpn'):
            if not os.path.exists(P('%s/issued/%s.crt' % (pki, c['nom']))):
                b['pre'].append(('certificat OpenVPN %s' % c['nom'], [er, 'build-client-full', c['nom'], 'nopass'], env, True))
        n = ipaddress.ip_network(r['ovpn_reseau'], strict=False)
        o = [entete(cfg).rstrip(), 'port %d' % int(r.get('ovpn_port') or 1194), 'proto %s' % r.get('proto', 'udp'), 'dev tun-mcie', 'dev-type tun',
             'ca %s/ca.crt' % pki, 'cert %s/issued/serveur.crt' % pki, 'key %s/private/serveur.key' % pki, 'dh none',
             'tls-crypt %s/tc.key' % pki, 'crl-verify %s/crl.pem' % pki, 'topology subnet', 'server %s %s' % (n.network_address, n.netmask),
             'client-config-dir /etc/openvpn/mcie-ccd', 'keepalive 10 120', 'data-ciphers AES-256-GCM:AES-128-GCM:CHACHA20-POLY1305',
             'user nobody', 'group nogroup', 'persist-key', 'persist-tun', 'status /run/openvpn-server/mcie-statut.log 30', 'verb 3']
        for net in vpn_reseaux_pousses(cfg):
            nn = ipaddress.ip_network(net, strict=False)
            o.append('push "route %s %s"' % (nn.network_address, nn.netmask))
        if r.get('tout_le_trafic'):
            o.append('push "redirect-gateway def1 bypass-dhcp"')
        for d in separer(r.get('dns')) or [str(next(n.hosts()))]:
            o.append('push "dhcp-option DNS %s"' % d)
        b['fichiers'].append(('/etc/openvpn/server/mcie.conf', '\n'.join(o) + '\n', 0o644))
        for c in L(cfg, 'vpn', 'clients_ovpn'):
            if c.get('ip'):
                b['fichiers'].append(('/etc/openvpn/mcie-ccd/%s' % c['nom'], 'ifconfig-push %s %s\n' % (c['ip'], n.netmask), 0o644))
        b['services'].append('openvpn-server@mcie')
    return b


def ovpn_client(cfg, nom):
    r = R(cfg, 'vpn')
    pki = '/etc/openvpn/mcie-pki'

    def f(p):
        t = lire(p)
        m = re.search(r'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----', t, re.S) if p.endswith('.crt') else None
        return (m.group(0) if m else t).strip()
    return ('# MCIE Server — OpenVPN : %s\nclient\ndev tun\nproto %s\nremote %s %d\nresolv-retry infinite\nnobind\npersist-key\npersist-tun\n'
            'remote-cert-tls server\ndata-ciphers AES-256-GCM:AES-128-GCM:CHACHA20-POLY1305\nverb 3\n'
            '<ca>\n%s\n</ca>\n<cert>\n%s\n</cert>\n<key>\n%s\n</key>\n<tls-crypt>\n%s\n</tls-crypt>\n') % (
        nom, r.get('proto', 'udp'), point_acces(cfg), int(r.get('ovpn_port') or 1194),
        f(pki + '/ca.crt'), f('%s/issued/%s.crt' % (pki, nom)), f('%s/private/%s.key' % (pki, nom)), f(pki + '/tc.key'))


# ------------------------------------------------------------------ web (Apache)
def php_socket():
    s = sorted(glob.glob(P('/run/php/php*-fpm.sock'))) or sorted(glob.glob(P('/etc/php/*/fpm')))
    if s:
        v = re.search(r'php/?(\d+\.\d+)', s[-1].replace(ROOT, ''))
        if v:
            return '/run/php/php%s-fpm.sock' % v.group(1)
    return '/run/php/php8.4-fpm.sock'


def certificat_pour(nom):
    le = '/etc/letsencrypt/live/%s/' % nom
    if os.path.exists(P(le + 'fullchain.pem')):
        return le + 'fullchain.pem', le + 'privkey.pem', True
    return CERT, CLE, False


def require(cfg, acces):
    if acces == 'tous':
        return 'Require all granted'
    nets = v4(reseaux(cfg, 'vert')) + (v4(reseaux(cfg, 'bleu')) if acces == 'vert+bleu' else []) + v4(confiance(cfg))
    return 'Require ip 127.0.0.1 %s' % ' '.join(dict.fromkeys(nets))


def gen_web(cfg):
    r = R(cfg, 'web')
    b = lot(services=['apache2'])
    o = [entete(cfg).rstrip(), '# Sites et proxy inverse gérés par MCIE Server', '']
    from . import serveurs
    for s in L(cfg, 'web', 'sites'):
        sock = serveurs.socket_php(cfg, s.get('php'))
        d = s.get('dossier') or '/var/www/vhosts/%s' % s['nom']
        crt, key, le = certificat_pour(s['nom'])
        corps = ['\tServerName %s' % s['nom']] + (['\tServerAlias %s' % ' '.join(separer(s.get('alias')))] if s.get('alias') else []) + [
            '\tDocumentRoot %s' % d, '\t<Directory %s>' % d, '\t\tOptions -Indexes +FollowSymLinks', '\t\tAllowOverride All',
            '\t\t%s' % require(cfg, s.get('acces', 'tous')), '\t</Directory>']
        if sock:
            corps += ['\t# PHP %s' % sock.split('php')[-1].split('-')[0], '\t<FilesMatch "\\.php$">', '\t\tSetHandler "proxy:unix:%s|fcgi://localhost"' % sock, '\t</FilesMatch>',
                      '\tDirectoryIndex index.php index.html']
        corps += ['\tErrorLog ${APACHE_LOG_DIR}/mcie-%s-erreurs.log' % s['nom'], '\tCustomLog ${APACHE_LOG_DIR}/mcie-%s-acces.log combined' % s['nom']]
        redir = s.get('https') and r.get('rediriger_https')
        o += ['<VirtualHost *:80>'] + (corps if not redir else corps[:1] + corps[1:2] * bool(s.get('alias')) + [
            '\tRewriteEngine On', '\tRewriteCond %{REQUEST_URI} !^/\\.well-known/acme-challenge/',
            '\tRewriteRule ^ https://%{HTTP_HOST}%{REQUEST_URI} [R=301,L]']) + ['</VirtualHost>', '']
        if s.get('https'):
            o += ['<IfModule mod_ssl.c>', '<VirtualHost *:443>'] + corps + [
                '\tSSLEngine on', '\tSSLCertificateFile %s' % crt, '\tSSLCertificateKeyFile %s' % key,
                '\t# certificat : %s' % ('Let\'s Encrypt' if le else 'certificat du serveur (demandez Let\'s Encrypt dans « Certificats »)')]
            if r.get('http2'):
                o.append('\tProtocols h2 http/1.1')
            if r.get('hsts'):
                o.append('\tHeader always set Strict-Transport-Security "max-age=31536000"')
            o += ['</VirtualHost>', '</IfModule>', '']
        b['post'].append(('dossier du site %s' % s['nom'], ['install', '-d', '-o', 'www-data', '-g', 'www-data', '-m', '2775', d], None, False))
        if not os.path.exists(P(d + '/index.html')) and not os.path.exists(P(d + '/index.php')):
            b['fichiers'].append((d + '/index.html', PAGE_WEB.replace('{{TITRE}}', s['nom']), 0o644))
    for p in L(cfg, 'web', 'proxys'):
        crt, key, le = certificat_pour(p['nom'])
        cible = p['cible'].rstrip('/') + '/'
        corps = ['\tServerName %s' % p['nom'], '\tProxyPreserveHost On', '\tProxyRequests Off',
                 '\tProxyPass /.well-known/acme-challenge/ !',
                 '\tProxyPass / %s%s' % (cible, ' upgrade=websocket' if p.get('websocket') else ''), '\tProxyPassReverse / %s' % cible,
                 '\t<Location />', '\t\t%s' % require(cfg, p.get('acces', 'tous')), '\t</Location>']
        if cible.startswith('https'):
            corps += ['\tSSLProxyEngine on'] + ([] if p.get('verifier_cert') else ['\tSSLProxyVerify none', '\tSSLProxyCheckPeerCN off',
                                                                                    '\tSSLProxyCheckPeerName off', '\tSSLProxyCheckPeerExpire off'])
        o += ['<VirtualHost *:80>', '\tServerName %s' % p['nom'], '\tRewriteEngine On', '\tRewriteCond %{REQUEST_URI} !^/\\.well-known/acme-challenge/',
              '\tRewriteRule ^ https://%{HTTP_HOST}%{REQUEST_URI} [R=301,L]', '</VirtualHost>',
              '<IfModule mod_ssl.c>', '<VirtualHost *:443>'] + corps + ['\tRequestHeader set X-Forwarded-Proto "https"', '\tSSLEngine on',
                                                                       '\tSSLCertificateFile %s' % crt, '\tSSLCertificateKeyFile %s' % key,
                                                                       '\tErrorLog ${APACHE_LOG_DIR}/mcie-proxy-%s-erreurs.log' % p['nom'],
                                                                       '</VirtualHost>', '</IfModule>', '']
    b['fichiers'].append(('/etc/apache2/sites-available/mcie.conf', '\n'.join(o), 0o644))
    b['fichiers'].append(('/etc/apache2/conf-available/mcie.conf', entete(cfg) +
                          'ServerName %s\nAlias /.well-known/acme-challenge/ %s/.well-known/acme-challenge/\n<Directory %s/.well-known/acme-challenge>\n'
                          '\tRequire all granted\n\tOptions None\n</Directory>\nServerTokens Prod\nServerSignature Off\nTraceEnable Off\n'
                          'Header always set X-Content-Type-Options "nosniff"\n' % (fqdn(cfg), ACME, ACME), 0o644))
    defaut = PAGE_WEB.replace('{{TITRE}}', fqdn(cfg)) if r.get('page_defaut', 'mcie') == 'mcie' else '<!doctype html><title>.</title>\n'
    b['fichiers'].append(('/var/www/html/index.html', defaut, 0o644))
    b['fichiers'].append(('/etc/apache2/sites-available/000-mcie-defaut.conf', entete(cfg) +
                          '<VirtualHost *:80>\n\tDocumentRoot /var/www/html\n\tErrorLog ${APACHE_LOG_DIR}/error.log\n'
                          '\tCustomLog ${APACHE_LOG_DIR}/access.log combined\n</VirtualHost>\n<IfModule mod_ssl.c>\n<VirtualHost *:443>\n'
                          '\tDocumentRoot /var/www/html\n\tSSLEngine on\n\tSSLCertificateFile %s\n\tSSLCertificateKeyFile %s\n</VirtualHost>\n</IfModule>\n'
                          % certificat_pour(fqdn(cfg))[:2], 0o644))
    mods = ['ssl', 'headers', 'rewrite', 'proxy', 'proxy_http', 'proxy_wstunnel', 'proxy_fcgi', 'setenvif'] + (['http2'] if r.get('http2') else [])
    b['pre'] += [('modules Apache', ['a2enmod', '-q'] + mods, None, False), ('configuration MCIE', ['a2enconf', '-q', 'mcie'], None, False),
                 ('sites MCIE', ['a2ensite', '-q', '000-mcie-defaut', 'mcie'], None, False), ('site Debian par défaut', ['a2dissite', '-q', '000-default'], None, False)]
    b['pre'].append(('dossier ACME', ['install', '-d', '-m', '755', ACME + '/.well-known/acme-challenge'], None, False))
    b['verifs'].append(('apachectl configtest', ['apachectl', 'configtest']))
    return b


PAGE_WEB = '''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{TITRE}}</title><style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#060c18 radial-gradient(900px 500px at 75% 0,rgba(31,107,255,.3),transparent 60%);
color:#e4eeff;font:16px/1.5 system-ui,sans-serif}.c{text-align:center;padding:40px;border:1px solid rgba(0,212,255,.3);border-radius:18px;background:rgba(12,22,44,.8)}
h1{margin:0 0 6px;font-size:2rem}p{color:#8fd6ff;margin:0}small{display:block;margin-top:18px;color:#6f89b3}</style></head>
<body><div class="c"><h1>{{TITRE}}</h1><p>Site hébergé par MCIE Server · Debian 13</p><small>Déposez vos pages dans le dossier du site.</small></div></body></html>
'''


# ------------------------------------------------------------------ bases de données
def sql_ch(s):
    return (s or '').replace('\\', '\\\\').replace("'", "''")


def gen_bdd(cfg):
    r = R(cfg, 'bdd')
    b = lot()
    vert = v4(reseaux(cfg, 'vert'))
    if r.get('mariadb'):
        b['fichiers'].append(('/etc/mysql/mariadb.conf.d/60-mcie.cnf', entete(cfg) + '[mysqld]\nbind-address = %s\ncharacter-set-server = utf8mb4\n'
                              'collation-server = utf8mb4_unicode_ci\n' % ('0.0.0.0' if r.get('mariadb_reseau') else '127.0.0.1'), 0o644))
        b['services'].append('mariadb')
        for x in L(cfg, 'bdd', 'bases'):
            if x.get('moteur') != 'mariadb':
                continue
            u = x.get('utilisateur') or x['nom']
            hotes = ['localhost'] + (['%s/%s' % (ipaddress.ip_network(n).network_address, ipaddress.ip_network(n).netmask) for n in vert] if x.get('reseau') else [])
            sql = 'CREATE DATABASE IF NOT EXISTS `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;' % x['nom']
            for h in hotes:
                sql += "CREATE USER IF NOT EXISTS '%s'@'%s' IDENTIFIED BY '%s';ALTER USER '%s'@'%s' IDENTIFIED BY '%s';GRANT ALL PRIVILEGES ON `%s`.* TO '%s'@'%s';" % (
                    u, h, sql_ch(x.get('mdp')), u, h, sql_ch(x.get('mdp')), x['nom'], u, h)
            b['post'].append(('base MariaDB %s' % x['nom'], ['mariadb', '-e', sql + 'FLUSH PRIVILEGES;'], None, False))
    if r.get('postgresql'):
        confs = sorted(glob.glob(P('/etc/postgresql/*/main')))
        rep = confs[-1].replace(ROOT, '') if confs else '/etc/postgresql/17/main'
        b['fichiers'].append((rep + '/conf.d/60-mcie.conf', entete(cfg) + "listen_addresses = '%s'\n" % ('*' if r.get('postgresql_reseau') else 'localhost'), 0o644))
        hba = lire(rep + '/pg_hba.conf')
        hba = re.sub(r'# MCIE début\n.*?# MCIE fin\n', '', hba, flags=re.S)
        bloc = '# MCIE début\n'
        for x in L(cfg, 'bdd', 'bases'):
            if x.get('moteur') == 'postgresql' and x.get('reseau'):
                for n in vert:
                    bloc += 'host\t%s\t%s\t%s\tscram-sha-256\n' % (x['nom'], x.get('utilisateur') or x['nom'], n)
        bloc += '# MCIE fin\n'
        if hba:
            b['fichiers'].append((rep + '/pg_hba.conf', hba.rstrip('\n') + '\n' + bloc, 0o640))
        b['services'].append('postgresql')
        for x in L(cfg, 'bdd', 'bases'):
            if x.get('moteur') != 'postgresql':
                continue
            u = x.get('utilisateur') or x['nom']
            sql = ("DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '%s') THEN CREATE ROLE \"%s\" LOGIN; END IF; END $$;\n"
                   "ALTER ROLE \"%s\" WITH LOGIN PASSWORD '%s';\n"
                   "SELECT 'CREATE DATABASE \"%s\" OWNER \"%s\"' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '%s')\\gexec\n") % (
                u, u, u, sql_ch(x.get('mdp')), x['nom'], u, x['nom'])
            b['post'].append(('base PostgreSQL %s' % x['nom'], ['runuser', '-u', 'postgres', '--', 'psql', '-v', 'ON_ERROR_STOP=1', '-q', '-c', sql.split('\n')[0]],
                              None, False))
            b['post'].append(('compte PostgreSQL %s' % u, ['runuser', '-u', 'postgres', '--', 'psql', '-q', '-c', sql.split('\n')[1]], None, False))
            b['post'].append(('création %s' % x['nom'], ['runuser', '-u', 'postgres', '--', 'psql', '-q', '-c',
                                                         'CREATE DATABASE "%s" OWNER "%s"' % (x['nom'], u)], None, False))
    return b


# ------------------------------------------------------------------ proxy Squid
def gen_proxy(cfg):
    r = R(cfg, 'proxy')
    b = lot(services=['squid'])
    nets = v4(reseaux(cfg, 'vert')) + v4(reseaux(cfg, 'bleu')) or ['192.168.0.0/16']
    o = [entete(cfg).rstrip()] + ['acl localnet src %s' % n for n in nets] + [
        'acl SSL_ports port 443', 'acl Safe_ports port 80 21 443 70 210 280 488 591 777 1025-65535', 'acl CONNECT method CONNECT',
        'acl mcie_bloques dstdomain "/etc/squid/mcie-bloques.txt"', 'acl mcie_autorises dstdomain "/etc/squid/mcie-autorises.txt"',
        'http_access deny !Safe_ports', 'http_access deny CONNECT !SSL_ports', 'http_access allow localhost manager', 'http_access deny manager',
        'http_access allow localnet mcie_autorises']
    if r.get('filtrage'):
        o.append('http_access deny mcie_bloques')
    if re.match(r'^\d\d:\d\d-\d\d:\d\d$', (r.get('horaires') or '').strip()):
        o += ['acl mcie_horaires time %s' % r['horaires'].strip(), 'http_access deny localnet !mcie_horaires']
    o += ['http_access allow localnet', 'http_access allow localhost', 'http_access deny all',
          'http_port %d' % int(r.get('port') or 3128)]
    if r.get('transparent'):
        o.append('http_port 3129 intercept')
    if int(r.get('cache_mo') or 0) > 0:
        o.append('cache_dir ufs /var/spool/squid %d 16 256' % int(r['cache_mo']))
    o += ['maximum_object_size 200 MB', 'coredump_dir /var/spool/squid', 'error_default_language fr', 'visible_hostname %s' % fqdn(cfg),
          'refresh_pattern ^ftp: 1440 20% 10080', 'refresh_pattern -i (/cgi-bin/|\\?) 0 0% 0', 'refresh_pattern . 0 20% 4320',
          'access_log daemon:/var/log/squid/access.log squid']
    dom = lambda t: '\n'.join('.' + d for d in (t or '').split()) or '.mcie.invalid'
    b['fichiers'] += [('/etc/squid/squid.conf', '\n'.join(o) + '\n', 0o644),
                      ('/etc/squid/mcie-bloques.txt', dom(r.get('bloques')) + '\n', 0o644),
                      ('/etc/squid/mcie-autorises.txt', dom(r.get('autorises')) + '\n', 0o644)]
    b['verifs'].append(('squid -k parse', ['squid', '-k', 'parse', '-f', '/etc/squid/squid.conf']))
    return b


# ------------------------------------------------------------------ IPS Suricata
def gen_ips(cfg):
    r = R(cfg, 'ips')
    b = lot(services=['suricata'])
    if r.get('mode') == 'ips':
        mode = '-q 0'
    else:
        ifs = separer(r.get('interfaces')) or zones(cfg)['rouge'] or [i['nom'] for i in systeme.interfaces_detectees()][:1] or ['eth0']
        mode = '--af-packet=%s' % ifs[0]
    b['fichiers'].append(('/etc/systemd/system/suricata.service.d/mcie.conf', entete(cfg) +
                          '[Service]\nType=simple\nExecStartPre=\nExecStartPre=/bin/rm -f /run/suricata.pid\nExecStart=\n'
                          'ExecStart=/usr/bin/suricata -c /etc/suricata/suricata.yaml --pidfile /run/suricata.pid %s\n' % mode, 0o644))
    srcs = [x for x in separer(r.get('sources')) if x != 'et/open']
    b['fichiers'] += minuteur('mcie-suricata-regles', 'mise à jour des règles Suricata',
                              '/bin/sh -c "suricata-update --no-test --no-reload && systemctl kill -s USR2 suricata || true"', '*-*-* 03:40:00')
    b['pre'] = [('systemd', ['systemctl', 'daemon-reload'], None, False)] + [('source %s' % s, ['suricata-update', 'enable-source', s], None, False) for s in srcs]
    if not os.path.exists(P('/var/lib/suricata/rules/suricata.rules')):
        b['pre'].append(('règles Suricata (premier téléchargement)', ['suricata-update', '--no-test'], None, False))
    b['post'].append(('mise à jour quotidienne des règles', ['systemctl', 'enable', '--now', 'mcie-suricata-regles.timer'], None, False))
    return b


# ------------------------------------------------------------------ bouclier
SCRIPT_BOUCLIER = r'''#!/bin/sh
# MCIE Server — bouclier anti-menaces : charge les listes publiques d'adresses malveillantes dans le pare-feu.
# Lancé chaque jour (mcie-bouclier.timer) ; à la main : sudo mcie-bouclier
set -u
SOURCES=/etc/mcie-server/bouclier.sources
DEST=/var/lib/mcie-server/bouclier.nft
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
: > "$T/tout"
while read -r url; do
	case "$url" in ''|\#*) continue ;; esac
	if curl -fsSL --max-time 120 "$url" >> "$T/tout"; then echo >> "$T/tout"; else logger -t mcie-bouclier "liste injoignable : $url"; fi
done < "$SOURCES"
# adresses IPv4 publiques seulement (les réseaux privés et réservés ne sont jamais bloqués)
grep -Eo '^[0-9]{1,3}(\.[0-9]{1,3}){3}(/[0-9]{1,2})?' "$T/tout" \
	| grep -Ev '^(0\.|10\.|127\.|169\.254\.|172\.(1[6-9]|2[0-9]|3[01])\.|192\.168\.|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.|22[4-9]\.|2[3-5][0-9]\.)' \
	| sort -u > "$T/ips"
N=$(wc -l < "$T/ips")
if [ "$N" -eq 0 ]; then logger -t mcie-bouclier "aucune adresse téléchargée : liste précédente conservée"; exit 0; fi
{ echo "flush set inet mcie bouclier4"; printf 'add element inet mcie bouclier4 { '; paste -sd, "$T/ips"; echo ' }'; } > "$T/bouclier.nft"
if nft -f "$T/bouclier.nft"; then
	install -m 600 "$T/bouclier.nft" "$DEST"
	date '+%F %T' > /var/lib/mcie-server/bouclier.etat; echo "$N" >> /var/lib/mcie-server/bouclier.etat
	logger -t mcie-bouclier "$N adresses ou réseaux bloqués"
else
	logger -t mcie-bouclier "chargement refusé par nftables (pare-feu MCIE actif ?)"
	exit 1
fi
'''


def gen_bouclier(cfg):
    r = R(cfg, 'bouclier')
    b = lot()
    b['fichiers'] += [('/usr/local/sbin/mcie-bouclier', SCRIPT_BOUCLIER, 0o755),
                      ('/etc/mcie-server/bouclier.sources', (r.get('sources') or '') + '\n', 0o644)]
    b['fichiers'] += minuteur('mcie-bouclier', 'bouclier anti-menaces', '/usr/local/sbin/mcie-bouclier', '*-*-* %s' % heure_cal(r.get('heure'), '04:20'),
                              apres='network-online.target nftables.service')
    b['verifs'].append(('sh -n mcie-bouclier', ['sh', '-n', '/usr/local/sbin/mcie-bouclier']))
    b['post'] += [('systemd', ['systemctl', 'daemon-reload'], None, False), ('minuteur', ['systemctl', 'enable', 'mcie-bouclier.timer'], None, False),
                  ('premier chargement (arrière-plan)', ['systemctl', 'start', '--no-block', 'mcie-bouclier.service'], None, False)]
    return b


# ------------------------------------------------------------------ fail2ban
FILTRE_ADMIN = '''# MCIE Server : échecs de connexion au portail d'administration
[Definition]
failregex = MCIE-ECHEC-CONNEXION ip=<HOST>\\b
ignoreregex =
'''


def gen_fail2ban(cfg):
    r = R(cfg, 'fail2ban')
    b = lot(services=['fail2ban'])
    ign = ['127.0.0.1/8', '::1'] + confiance(cfg) + separer(r.get('ignorer'))
    o = [entete(cfg).rstrip(), '[DEFAULT]', 'bantime = %dm' % int(r.get('duree') or 60), 'findtime = %dm' % int(r.get('fenetre') or 10),
         'maxretry = %d' % int(r.get('essais') or 5), 'ignoreip = %s' % ' '.join(dict.fromkeys(ign)),
         'banaction = nftables-multiport', 'banaction_allports = nftables-allports', 'backend = systemd', '',
         '[sshd]', 'enabled = true', 'port = %d' % int(cfg['serveur'].get('ssh_port') or 22), '',
         '[mcie-admin]', 'enabled = true', 'port = %d' % port(cfg, 'admin'), 'filter = mcie-admin',
         'journalmatch = _SYSTEMD_UNIT=mcie-server-admin.service', '']
    if r.get('recidive'):
        o += ['[recidive]', 'enabled = true', 'backend = auto', 'logpath = /var/log/fail2ban.log', 'bantime = 1w', 'findtime = 1d', '']
    if actif(cfg, 'web'):
        o += ['[apache-auth]', 'enabled = true', 'backend = auto', 'logpath = /var/log/apache2/*error.log', '']
    if actif(cfg, 'ftp'):
        o += ['[vsftpd]', 'enabled = true', 'backend = auto', 'logpath = /var/log/vsftpd.log', '']
    b['fichiers'] += [('/etc/fail2ban/jail.d/mcie.local', '\n'.join(o), 0o644), ('/etc/fail2ban/filter.d/mcie-admin.conf', FILTRE_ADMIN, 0o644)]
    b['pre'].append(('journal fail2ban', ['touch', '/var/log/fail2ban.log'], None, False))
    b['verifs'].append(('fail2ban-client -t', ['fail2ban-client', '-t']))
    return b


# ------------------------------------------------------------------ sauvegarde restic
def gen_sauvegarde(cfg):
    r = R(cfg, 'sauvegarde')
    b = lot()
    mdp = r.get('mdp') or lire('/etc/mcie-server/restic.mdp').strip() or secrets.token_urlsafe(24)
    b['fichiers'] += [
        ('/etc/mcie-server/restic.mdp', mdp + '\n', 0o600),
        ('/etc/mcie-server/restic.env', entete(cfg) + 'RESTIC_REPOSITORY=%s\nRESTIC_PASSWORD_FILE=/etc/mcie-server/restic.mdp\nRESTIC_CACHE_DIR=/var/cache/restic\n'
         'JOURS=%d\nSEMAINES=%d\nMOIS=%d\nBDD=%d\nVERIFIER=%d\nALERTE=%d\n' % (
             r.get('destination') or '/srv/sauvegardes/restic', int(r.get('jours') or 0), int(r.get('semaines') or 0), int(r.get('mois') or 0),
             1 if r.get('bdd') else 0, 1 if r.get('verifier') else 0, 1 if r.get('alerte') else 0), 0o600),
        ('/etc/mcie-server/restic.dossiers', (r.get('dossiers') or '/etc') + '\n', 0o600),
        ('/etc/mcie-server/restic.exclusions', (r.get('exclusions') or '') + '\n', 0o600),
        ('/usr/local/sbin/mcie-sauvegarde', SCRIPT_SAUVEGARDE, 0o755)]
    b['fichiers'] += minuteur('mcie-sauvegarde', 'sauvegarde restic', '/usr/local/sbin/mcie-sauvegarde', '*-*-* %s' % heure_cal(r.get('heure'), '02:30'))
    b['verifs'].append(('sh -n mcie-sauvegarde', ['sh', '-n', '/usr/local/sbin/mcie-sauvegarde']))
    b['post'] += [('systemd', ['systemctl', 'daemon-reload'], None, False), ('minuteur', ['systemctl', 'enable', '--now', 'mcie-sauvegarde.timer'], None, False)]
    return b


SCRIPT_SAUVEGARDE = r'''#!/bin/sh
# MCIE Server — sauvegarde restic (chiffrée, dédupliquée). Lancée chaque nuit par mcie-sauvegarde.timer.
#   sudo mcie-sauvegarde                  sauvegarde maintenant
#   sudo mcie-sauvegarde --instantanes    liste les sauvegardes
#   sudo mcie-sauvegarde --verifier       vérifie le dépôt
#   sudo mcie-sauvegarde --restaurer ID [CHEMIN]   restaure dans /var/restauration/ID (sans rien écraser)
set -u
. /etc/mcie-server/restic.env
export RESTIC_REPOSITORY RESTIC_PASSWORD_FILE RESTIC_CACHE_DIR
ETAT=/var/lib/mcie-server/sauvegarde.etat
case "${1:-}" in
	--instantanes) exec restic snapshots --tag mcie ;;
	--json) exec restic snapshots --tag mcie --json ;;
	--verifier) exec restic check ;;
	--restaurer)
		ID="${2:?identifiant de la sauvegarde}"; DEST=/var/restauration/$ID
		mkdir -p "$DEST"
		if [ -n "${3:-}" ]; then restic restore "$ID" --target "$DEST" --include "$3"; else restic restore "$ID" --target "$DEST"; fi
		echo "Fichiers restaurés dans $DEST (rien n'a été écrasé sur le serveur)."; exit 0 ;;
esac
LOG=/var/log/mcie-sauvegarde.log
exec >>"$LOG" 2>&1
echo "===== $(date '+%F %T') : début de la sauvegarde vers $RESTIC_REPOSITORY"
case "$RESTIC_REPOSITORY" in /*) mkdir -p "$RESTIC_REPOSITORY" ;; esac
restic cat config >/dev/null 2>&1 || restic init || { echo "dépôt inaccessible"; echo "$(date '+%F %T') ECHEC dépôt" > "$ETAT"; exit 1; }
if [ "$BDD" = 1 ]; then
	mkdir -p /var/backups/mcie-bdd; chmod 700 /var/backups/mcie-bdd
	if command -v mariadb-dump >/dev/null && systemctl is-active --quiet mariadb; then
		mariadb-dump --all-databases --single-transaction --routines --events > /var/backups/mcie-bdd/mariadb.sql || echo "export MariaDB en échec"
	fi
	if command -v pg_dumpall >/dev/null && systemctl is-active --quiet postgresql; then
		runuser -u postgres -- pg_dumpall > /var/backups/mcie-bdd/postgresql.sql || echo "export PostgreSQL en échec"
	fi
	[ -x /usr/local/sbin/mcie-applis ] && /usr/local/sbin/mcie-applis sauver-bases
elif [ -f /etc/mcie-server/apps/mariadb10.env ] && [ -x /usr/local/sbin/mcie-applis ]; then
	/usr/local/sbin/mcie-applis sauver-bases
fi
LISTE=$(mktemp)
while read -r d; do [ -n "$d" ] && [ -e "$d" ] && echo "$d"; done < /etc/mcie-server/restic.dossiers > "$LISTE"
{ [ "$BDD" = 1 ] || [ -f /etc/mcie-server/apps/mariadb10.env ]; } && [ -d /var/backups/mcie-bdd ] && echo /var/backups/mcie-bdd >> "$LISTE"
# applications en conteneurs : fichiers (Nextcloud, GLPI, OCS, Kanboard) et secrets ; les bases sont exportées ci-dessus
[ -d /var/lib/mcie-server/apps ] && echo /var/lib/mcie-server/apps >> "$LISTE" && printf '%s\n' '/var/lib/mcie-server/apps/*/db' > /etc/mcie-server/restic.exclusions.applis
[ -d /etc/mcie-server/apps ] && echo /etc/mcie-server/apps >> "$LISTE"
[ -d /var/lib/mcie-server/mariadb10 ] && printf '%s\n' /var/lib/mcie-server/mariadb10 >> "$LISTE.excl"   # exportée ci-dessus (mcie-bdd)
# applications MCIE (ITSM, Supervision, Kanban, Visio, Cloud) : sauvegarde cohérente par l'application, puis configuration et données
for a in /etc/mcie-itsm /etc/mcie-supervision /etc/mcie-kanban /etc/mcie-visio /etc/mcie-cloud; do
	[ -f "$a/app.json" ] || continue
	n=$(basename "$a")
	[ -x "/usr/local/sbin/$n-sauvegarde" ] && { "/usr/local/sbin/$n-sauvegarde" || echo "sauvegarde de $n en échec"; }
	echo "$a" >> "$LISTE"; [ -d "/var/lib/$n" ] && echo "/var/lib/$n" >> "$LISTE"
done
EXCL_APPLIS=""
[ -f /etc/mcie-server/restic.exclusions.applis ] && EXCL_APPLIS="--exclude-file=/etc/mcie-server/restic.exclusions.applis"
[ -s "$LISTE.excl" ] && EXCL_APPLIS="$EXCL_APPLIS --exclude-file=$LISTE.excl"
# shellcheck disable=SC2086
restic backup --tag mcie --one-file-system --exclude-caches --exclude-file=/etc/mcie-server/restic.exclusions $EXCL_APPLIS --files-from="$LISTE"
RC=$?
rm -f "$LISTE" "$LISTE.excl"
restic forget --tag mcie --keep-daily "$JOURS" --keep-weekly "$SEMAINES" --keep-monthly "$MOIS" --prune || RC=$?
if [ "$VERIFIER" = 1 ] && [ "$(date +%u)" = 7 ]; then restic check || RC=$?; fi
if [ "$RC" = 0 ]; then echo "$(date '+%F %T') OK" > "$ETAT"; else echo "$(date '+%F %T') ECHEC code $RC" > "$ETAT"; fi
echo "===== $(date '+%F %T') : fin (code $RC)"
if [ "$RC" != 0 ] && [ "$ALERTE" = 1 ]; then
	mcie-server --alerte "Sauvegarde en échec" "La sauvegarde restic a échoué (code $RC). Journal : /var/log/mcie-sauvegarde.log" || true
fi
exit "$RC"
'''


# ------------------------------------------------------------------ antivirus
def gen_antivirus(cfg):
    r = R(cfg, 'antivirus')
    b = lot(services=['clamav-freshclam', 'clamav-daemon'])
    script = ('#!/bin/sh\n# MCIE Server — analyse antivirus planifiée (ClamAV).\nset -u\nLOG=/var/log/mcie-antivirus.log\nQ=/var/lib/mcie-server/quarantaine\n'
              'mkdir -p "$Q"; chmod 700 "$Q"\necho "===== $(date \'+%%F %%T\')" >> "$LOG"\nRC=0\n'
              'for d in %s; do [ -e "$d" ] || continue; clamdscan --multiscan --fdpass --infected %s"$d" >> "$LOG" 2>&1 || RC=$?; done\n'
              'if [ "$RC" = 1 ]; then mcie-server --alerte "Virus détecté" "Fichiers infectés : voir /var/log/mcie-antivirus.log" || true; fi\n'
              'exit 0\n') % (' '.join("'%s'" % d.replace("'", '') for d in (r.get('dossiers') or '').split()), '--move="$Q" ' if r.get('quarantaine') else '')
    b['fichiers'].append(('/usr/local/sbin/mcie-antivirus', script, 0o755))
    b['fichiers'] += minuteur('mcie-antivirus', 'analyse antivirus', '/usr/local/sbin/mcie-antivirus',
                              '%s *-*-* %s' % (r.get('jour', 'Sun'), heure_cal(r.get('heure'), '03:15')))
    b['verifs'].append(('sh -n mcie-antivirus', ['sh', '-n', '/usr/local/sbin/mcie-antivirus']))
    b['post'] += [('systemd', ['systemctl', 'daemon-reload'], None, False), ('minuteur', ['systemctl', 'enable', '--now', 'mcie-antivirus.timer'], None, False)]
    return b


# ------------------------------------------------------------------ NTP, FTP, NUT, SNMP, impression, chat, supervision, mises à jour
def gen_ntp(cfg):
    r = R(cfg, 'ntp')
    b = lot(services=['chrony'])
    b['fichiers'].append(('/etc/chrony/sources.d/mcie.sources', entete(cfg) + '\n'.join(l.strip() for l in (r.get('sources') or '').splitlines() if l.strip()) + '\n', 0o644))
    allow = (reseaux(cfg, 'vert') + reseaux(cfg, 'bleu')) if r.get('serveur_lan') else []
    b['fichiers'].append(('/etc/chrony/conf.d/mcie.conf', entete(cfg) + ''.join('allow %s\n' % n for n in allow), 0o644))
    return b


def gen_ftp(cfg):
    r = R(cfg, 'ftp')
    b = lot(services=['vsftpd'])
    crt, key, _ = certificat_pour(fqdn(cfg))
    o = [entete(cfg).rstrip(), 'listen=YES', 'listen_ipv6=NO', 'anonymous_enable=%s' % ('YES' if r.get('anonyme') else 'NO'), 'anon_root=/srv/ftp',
         'no_anon_password=YES', 'local_enable=YES', 'write_enable=YES', 'local_umask=007', 'chroot_local_user=YES', 'allow_writeable_chroot=YES',
         'dirmessage_enable=YES', 'use_localtime=YES', 'xferlog_enable=YES', 'dual_log_enable=YES', 'vsftpd_log_file=/var/log/vsftpd.log',
         'connect_from_port_20=YES', 'pasv_enable=YES', 'pasv_min_port=10100', 'pasv_max_port=10120', 'secure_chroot_dir=/var/run/vsftpd/empty',
         'pam_service_name=mcie-vsftpd', 'utf8_filesystem=YES', 'ftpd_banner=MCIE Server FTP']
    if r.get('utilisateurs'):
        o += ['userlist_enable=YES', 'userlist_deny=NO', 'userlist_file=/etc/mcie-server/ftp-utilisateurs']
        b['fichiers'].append(('/etc/mcie-server/ftp-utilisateurs', '\n'.join(separer(r['utilisateurs'])) + '\n', 0o644))
    o += ['ssl_enable=YES', 'rsa_cert_file=%s' % crt, 'rsa_private_key_file=%s' % key, 'allow_anon_ssl=NO',
          'force_local_logins_ssl=%s' % ('YES' if r.get('ftps') else 'NO'), 'force_local_data_ssl=%s' % ('YES' if r.get('ftps') else 'NO'),
          'ssl_tlsv1=NO', 'ssl_sslv2=NO', 'ssl_sslv3=NO', 'require_ssl_reuse=NO', 'ssl_ciphers=HIGH']
    b['fichiers'].append(('/etc/vsftpd.conf', '\n'.join(o) + '\n', 0o644))
    # PAM sans pam_shells : les comptes « fichiers seulement » (shell /usr/sbin/nologin) peuvent utiliser le FTP
    b['fichiers'].append(('/etc/pam.d/mcie-vsftpd', '# MCIE Server : FTP\nauth required pam_listfile.so item=user sense=deny file=/etc/ftpusers onerr=succeed\n'
                          '@include common-auth\n@include common-account\n@include common-session\n', 0o644))
    if r.get('anonyme'):
        b['post'].append(('dossier FTP anonyme', ['install', '-d', '-m', '755', '/srv/ftp'], None, False))
    return b


def gen_onduleur(cfg):
    r = R(cfg, 'onduleur')
    b = lot()
    mode = r.get('mode', 'standalone')
    nom = r.get('nom') or 'ups'
    u, p = r.get('utilisateur') or 'monuser', r.get('mdp') or 'secret'
    b['fichiers'].append(('/etc/nut/nut.conf', entete(cfg) + 'MODE=%s\n' % mode, 0o640))
    if mode != 'netclient':
        b['fichiers'] += [
            ('/etc/nut/ups.conf', entete(cfg) + 'maxretry = 3\n\n[%s]\n\tdriver = %s\n\tport = %s\n\tdesc = "Onduleur MCIE Server"\n'
             '\toverride.battery.charge.low = %d\n\tignorelb\n' % (nom, r.get('pilote') or 'usbhid-ups', r.get('port') or 'auto', int(r.get('batterie') or 20)), 0o640),
            ('/etc/nut/upsd.conf', entete(cfg) + 'LISTEN 127.0.0.1 3493\n' + ('LISTEN 0.0.0.0 3493\n' if mode == 'netserver' else ''), 0o640),
            ('/etc/nut/upsd.users', entete(cfg) + '[%s]\n\tpassword = %s\n\tupsmon primary\n' % (u, p), 0o640)]
        moniteur = '%s@localhost 1 %s %s primary' % (nom, u, p)
    else:
        moniteur = '%s 1 %s %s secondary' % (r.get('serveur') or 'ups@localhost', u, p)
    b['fichiers'].append(('/etc/nut/upsmon.conf', entete(cfg) + 'MONITOR %s\nMINSUPPLIES 1\nSHUTDOWNCMD "/sbin/shutdown -h +0"\n'
                          'POLLFREQ 5\nPOLLFREQALERT 5\nHOSTSYNC 15\nDEADTIME 15\nPOWERDOWNFLAG /etc/killpower\nFINALDELAY 5\n' % moniteur, 0o640))
    b['post'].append(('droits NUT', ['chgrp', '-R', 'nut', '/etc/nut'], None, False))
    b['services'] = ['nut-monitor'] if mode == 'netclient' else ['nut-server', 'nut-monitor']
    return b


def gen_snmp(cfg):
    r = R(cfg, 'snmp')
    b = lot(services=['snmpd'])
    nets = v4(separer(r.get('reseaux'))) or v4(reseaux(cfg, 'vert'))
    o = [entete(cfg).rstrip(), 'agentAddress udp:161,udp6:[::1]:161', 'rocommunity %s 127.0.0.1' % (r.get('communaute') or 'public')]
    o += ['rocommunity %s %s' % (r.get('communaute') or 'public', n) for n in nets]
    o += ['sysLocation %s' % (r.get('lieu') or cfg['serveur'].get('ville') or '-'), 'sysContact %s' % (r.get('contact') or cfg['serveur'].get('email_alertes') or 'root'),
          'sysServices 72', 'includeDir /etc/snmp/snmpd.conf.d']
    if r.get('v3_utilisateur') and len(r.get('v3_mdp') or '') >= 8:
        o.append('rouser %s priv' % r['v3_utilisateur'])
        b['fichiers'].append(('/etc/snmp/snmpd.conf.d/mcie-v3.conf', 'createUser %s SHA "%s" AES "%s"\n' % (r['v3_utilisateur'], r['v3_mdp'], r['v3_mdp']), 0o600))
    b['fichiers'].append(('/etc/snmp/snmpd.conf', '\n'.join(o) + '\n', 0o600))
    return b


def gen_impression(cfg):
    r = R(cfg, 'impression')
    b = lot(services=['cups'])
    b['post'].append(('partage CUPS', ['cupsctl', '--share-printers' if r.get('partager') else '--no-share-printers',
                                       '--remote-admin' if r.get('admin_distante') else '--no-remote-admin'], None, False))
    return b


def gen_chat(cfg):
    r = R(cfg, 'chat')
    b = lot(services=['prosody'])
    dom = r.get('domaine') or cfg['serveur'].get('domaine') or fqdn(cfg)
    crt, key, _ = certificat_pour(fqdn(cfg))
    o = ['-- ' + entete(cfg)[2:].rstrip(), 'VirtualHost "%s"' % dom, '\tssl = { certificate = "/etc/prosody/certs/mcie.crt"; key = "/etc/prosody/certs/mcie.key"; }']
    if not r.get('federation'):
        o.append('\tmodules_disabled = { "s2s" }')
    if r.get('salons'):
        o += ['', 'Component "conference.%s" "muc"' % dom, '\tmodules_enabled = { "muc_mam" }']
    b['fichiers'].append(('/etc/prosody/conf.d/mcie.cfg.lua', '\n'.join(o) + '\n', 0o644))
    b['pre'] += [('certificat Prosody', ['install', '-o', 'root', '-g', 'prosody', '-m', '644', crt, '/etc/prosody/certs/mcie.crt'], None, False),
                 ('clé Prosody', ['install', '-o', 'root', '-g', 'prosody', '-m', '640', key, '/etc/prosody/certs/mcie.key'], None, False)]
    b['verifs'].append(('prosodyctl check config', ['prosodyctl', 'check', 'config']))
    for c in L(cfg, 'chat', 'comptes'):
        b['post'].append(('compte XMPP %s' % c['nom'], ['prosodyctl', 'register', c['nom'], dom, c.get('mdp') or ''], None, False))
    return b


def gen_supervision(cfg):
    r = R(cfg, 'supervision')
    b = lot(services=['vnstat'])
    if r.get('smart'):
        b['fichiers'].append(('/etc/smartd.conf', entete(cfg) + 'DEVICESCAN -a -o on -S on -n standby,q -s (S/../.././02|L/../../6/03) -W 4,45,55 '
                              '-m root -M exec /usr/share/smartmontools/smartd-runner\n', 0o644))
        b['services'].append('smartmontools')
    return b


def gen_majauto(cfg):
    r = R(cfg, 'majauto')
    b = lot()
    orig = ['"origin=Debian,codename=${distro_codename}-security,label=Debian-Security";',
            '"origin=Debian,codename=${distro_codename},label=Debian-Security";']
    if r.get('toutes'):
        orig += ['"origin=Debian,codename=${distro_codename},label=Debian";', '"origin=Debian,codename=${distro_codename}-updates";']
    mail = cfg['serveur'].get('email_alertes') or 'root'
    b['fichiers'] += [
        ('/etc/apt/apt.conf.d/20auto-upgrades', 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\nAPT::Periodic::AutocleanInterval "7";\n', 0o644),
        ('/etc/apt/apt.conf.d/52mcie-unattended', '// ' + entete(cfg)[2:] + '#clear Unattended-Upgrade::Origins-Pattern;\nUnattended-Upgrade::Origins-Pattern {\n\t%s\n};\n'
         'Unattended-Upgrade::Automatic-Reboot "%s";\nUnattended-Upgrade::Automatic-Reboot-Time "%s";\nUnattended-Upgrade::Remove-Unused-Dependencies "%s";\n'
         'Unattended-Upgrade::Mail "%s";\nUnattended-Upgrade::MailReport "only-on-error";\n' % (
             '\n\t'.join(orig), 'true' if r.get('redemarrer') else 'false', (r.get('heure_redemarrage') or '04:00').strip(),
             'true' if r.get('nettoyer') else 'false', mail), 0o644)]
    return b


def gen_messagerie(cfg):
    return lot()


def gen_conteneurs(cfg):
    return lot()



def vhost_appli(cfg, nom, cible, acces, nextcloud=False, racine=None):
    """Hôte virtuel HTTPS en proxy inverse vers une application en conteneur (applis.py)."""
    crt, key, le = certificat_pour(nom)
    o = ['<VirtualHost *:80>', '\tServerName %s' % nom, '\tRewriteEngine On', '\tRewriteCond %{REQUEST_URI} !^/\\.well-known/acme-challenge/',
         '\tRewriteRule ^ https://%{HTTP_HOST}%{REQUEST_URI} [R=301,L]', '</VirtualHost>', '<IfModule mod_ssl.c>', '<VirtualHost *:443>',
         '\tServerName %s' % nom, '\tProxyPreserveHost On', '\tProxyRequests Off', '\tProxyTimeout 3600',
         '\tProxyPass /.well-known/acme-challenge/ !']
    if racine:
        o.append('\tRedirectMatch ^/$ %s' % racine)
    if nextcloud:
        o += ['\tRedirect 301 /.well-known/carddav /remote.php/dav', '\tRedirect 301 /.well-known/caldav /remote.php/dav',
              '\tLimitRequestBody 0', '\tHeader always set Strict-Transport-Security "max-age=15552000; includeSubDomains"']
    o += ['\tProxyPass / %s upgrade=websocket' % cible, '\tProxyPassReverse / %s' % cible,
          '\t<Location />', '\t\t%s' % require(cfg, acces), '\t</Location>',
          '\tRequestHeader set X-Forwarded-Proto "https"', '\tSSLEngine on', '\tSSLCertificateFile %s' % crt, '\tSSLCertificateKeyFile %s' % key,
          '\tErrorLog ${APACHE_LOG_DIR}/mcie-appli-%s-erreurs.log' % nom, '</VirtualHost>', '</IfModule>', '']
    return o


def gen_applis(cfg):
    from . import applis
    return applis.lot_applis(cfg, actif, lot, entete, vhost_appli)


def _serveur(nom):
    def gen(cfg):
        import sys
        from . import serveurs
        return getattr(serveurs, 'gen_' + nom)(cfg, sys.modules[__name__])
    return gen


def gen_php(cfg):
    from . import serveurs
    return serveurs.gen_php(cfg)


GENERATEURS = {'systeme': gen_systeme, 'reseau': gen_reseau, 'parefeu': gen_parefeu, 'annuaire': gen_annuaire, 'partages': gen_partages,
               'dhcpdns': gen_dhcpdns, 'vpn': gen_vpn, 'web': gen_web, 'bdd': gen_bdd, 'proxy': gen_proxy, 'ips': gen_ips,
               'bouclier': gen_bouclier, 'fail2ban': gen_fail2ban, 'sauvegarde': gen_sauvegarde, 'antivirus': gen_antivirus,
               'ntp': gen_ntp, 'ftp': gen_ftp, 'onduleur': gen_onduleur, 'snmp': gen_snmp, 'impression': gen_impression,
               'chat': gen_chat, 'supervision': gen_supervision, 'majauto': gen_majauto, 'messagerie': gen_messagerie,
               'conteneurs': gen_conteneurs, 'applis': gen_applis,
               'php': gen_php, 'nginx': _serveur('nginx'), 'tomcat': _serveur('tomcat'), 'mariadb10': _serveur('mariadb10'),
               'phpmyadmin': _serveur('phpmyadmin')}
for _c in M.MCIE_PAR_CLE:
    from . import serveurs as _sv
    GENERATEURS[_c] = (lambda f: (lambda cfg: f(cfg, None)))(_sv.gen_mcie(_c))
APPLIS_CLES = ['glpi', 'ocs', 'zabbix', 'kanboard', 'nextcloud']

# Ordre d'application : système, réseau, puis les services, le pare-feu en dernier (il dépend des ports de tous les modules)
ORDRE = ['systeme', 'reseau', 'ntp', 'annuaire', 'partages', 'dhcpdns', 'vpn', 'php', 'web', 'nginx', 'tomcat', 'bdd', 'phpmyadmin', 'proxy', 'ftp', 'impression', 'chat',
         'onduleur', 'snmp', 'supervision', 'majauto', 'sauvegarde', 'antivirus', 'fail2ban', 'bouclier', 'ips', 'parefeu',
         'messagerie', 'conteneurs', 'mariadb10', 'applis'] + list(M.MCIE_PAR_CLE)
