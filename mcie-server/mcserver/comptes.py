# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : utilisateurs et groupes (comptes locaux Linux + Samba, Samba AD DC, annuaire distant)."""
import re

from .core import APT_ENV, DRY, ROOT, Invalide, run
from . import gen

RE_COMPTE = re.compile(r'^[a-z_][a-z0-9_.-]{0,31}$')
GROUPES_SYSTEME_AD = {'Allowed RODC Password Replication Group', 'Denied RODC Password Replication Group', 'Cert Publishers',
                      'RAS and IAS Servers', 'DnsUpdateProxy', 'DnsAdmins', 'Read-only Domain Controllers', 'Enterprise Read-only Domain Controllers',
                      'Group Policy Creator Owners', 'Domain Controllers', 'Domain Computers', 'Schema Admins', 'Enterprise Admins',
                      'Domain Guests', 'Protected Users', 'Key Admins', 'Enterprise Key Admins', 'Cloneable Domain Controllers'}


def mode(cfg):
    m = cfg['modules']['annuaire']['reglages'].get('mode', 'local') if cfg['modules']['annuaire'].get('actif') else 'local'
    if m == 'ad' and not gen.ad_pret(cfg):
        raise Invalide('Le domaine Active Directory n\'est pas encore créé : page « Fournisseur de comptes » › « Créer le domaine ».')
    return m


def nom_ok(n, lib='Identifiant'):
    n = (n or '').strip().lower()
    if not RE_COMPTE.match(n):
        raise Invalide('%s : lettres minuscules, chiffres, point, tiret ou souligné ; commence par une lettre (32 max.).' % lib)
    return n


def mdp_ok(cfg, p):
    mini = int(cfg['modules']['annuaire']['reglages'].get('mdp_min') or 10)
    if len(p or '') < mini:
        raise Invalide('Mot de passe : %d caractères minimum.' % mini)
    if not (re.search(r'[A-Za-z]', p) and re.search(r'[0-9\W_]', p)):
        raise Invalide('Mot de passe : mélangez lettres et chiffres ou symboles.')
    return p


DEMO_U = [{'nom': 'serge', 'complet': 'Serge Martins', 'mail': 'serge@inframcie.fr', 'actif': True, 'groupes': ['direction', 'compta']},
          {'nom': 'claire', 'complet': 'Claire Dubois', 'mail': 'claire@inframcie.fr', 'actif': True, 'groupes': ['compta']},
          {'nom': 'stagiaire', 'complet': 'Stagiaire 2026', 'mail': '', 'actif': False, 'groupes': []}]
DEMO_G = [{'nom': 'compta', 'membres': ['serge', 'claire']}, {'nom': 'direction', 'membres': ['serge']}, {'nom': 'atelier', 'membres': []}]


# ------------------------------------------------------------------ lecture
def utilisateurs(cfg):
    if DRY and ROOT:
        return DEMO_U
    m = mode(cfg)
    if m == 'ad':
        rc, out = run(['samba-tool', 'user', 'list'], ro=True, timeout=30)
        noms = sorted(x for x in out.splitlines() if x and x not in ('krbtgt',)) if rc == 0 else []
        res = []
        for n in noms:
            rc, det = run(['samba-tool', 'user', 'show', n, '--attributes=displayName,mail,userAccountControl,memberOf'], ro=True, timeout=20)
            d = dict(re.findall(r'^(\w+): (.*)$', det, re.M))
            uac = int(d.get('userAccountControl', '512') or 512)
            res.append({'nom': n, 'complet': d.get('displayName', ''), 'mail': d.get('mail', ''), 'actif': not (uac & 2),
                        'groupes': re.findall(r'memberOf: CN=([^,]+)', det)})
        return res
    if m == 'distant':
        return ldap_utilisateurs(cfg)
    res = []
    rc, out = run(['getent', 'passwd'], ro=True, timeout=20)
    grp = groupes(cfg)
    for l in out.splitlines():
        c = l.split(':')
        if len(c) >= 7 and c[2].isdigit() and 1000 <= int(c[2]) < 60000:
            rc2, st = run(['passwd', '-S', c[0]], ro=True, timeout=10)
            res.append({'nom': c[0], 'complet': c[4].split(',')[0], 'mail': '', 'actif': ' L ' not in ' %s ' % st,
                        'shell': c[6], 'groupes': [g['nom'] for g in grp if c[0] in g['membres']]})
    return sorted(res, key=lambda u: u['nom'])


def groupes(cfg):
    if DRY and ROOT:
        return DEMO_G
    m = mode(cfg)
    if m == 'ad':
        rc, out = run(['samba-tool', 'group', 'list'], ro=True, timeout=30)
        res = []
        for g in sorted(out.splitlines()):
            if not g or g in GROUPES_SYSTEME_AD:
                continue
            rc, mem = run(['samba-tool', 'group', 'listmembers', g], ro=True, timeout=20)
            res.append({'nom': g, 'membres': sorted(x for x in mem.splitlines() if x)})
        return res
    if m == 'distant':
        return ldap_groupes(cfg)
    res = []
    rc, out = run(['getent', 'group'], ro=True, timeout=20)
    for l in out.splitlines():
        c = l.split(':')
        if len(c) >= 4 and c[2].isdigit() and 1000 <= int(c[2]) < 60000 and not _groupe_perso(c[0], c[2]):
            res.append({'nom': c[0], 'membres': [x for x in c[3].split(',') if x]})
    return sorted(res, key=lambda g: g['nom'])


def _groupe_perso(nom, gid):
    rc, out = run(['getent', 'passwd', nom], ro=True, timeout=10)
    return rc == 0 and out.split(':')[3:4] == [gid]


def _ldap_cmd(cfg, filtre, attrs):
    r = cfg['modules']['annuaire']['reglages']
    cmd = ['ldapsearch', '-LLL', '-x', '-o', 'ldif-wrap=no', '-H', r.get('uri', ''), '-b', r.get('base_dn', '')]
    if r.get('starttls'):
        cmd.append('-ZZ')
    if r.get('bind_dn'):
        cmd += ['-D', r['bind_dn'], '-y', '/dev/stdin']
    return run(cmd + [filtre] + attrs, inp=r.get('bind_mdp', '') if r.get('bind_dn') else None, ro=True, timeout=30)


def ldap_utilisateurs(cfg):
    rc, out = _ldap_cmd(cfg, '(|(objectClass=posixAccount)(objectClass=user))', ['uid', 'sAMAccountName', 'cn', 'displayName', 'mail'])
    if rc != 0:
        raise Invalide('Annuaire distant injoignable (code %s) : %s' % (rc, out[-300:]))
    res = []
    for bloc in out.split('\n\n'):
        d = {}
        for l in bloc.splitlines():
            k, _, v = l.partition(': ')
            d.setdefault(k, v)
        n = d.get('uid') or d.get('sAMAccountName')
        if n and not n.endswith('$'):
            res.append({'nom': n, 'complet': d.get('displayName') or d.get('cn', ''), 'mail': d.get('mail', ''), 'actif': True, 'groupes': []})
    return sorted(res, key=lambda u: u['nom'])


def ldap_groupes(cfg):
    rc, out = _ldap_cmd(cfg, '(|(objectClass=posixGroup)(objectClass=group))', ['cn', 'memberUid', 'member'])
    res = []
    for bloc in out.split('\n\n'):
        d, mem = {}, []
        for l in bloc.splitlines():
            k, _, v = l.partition(': ')
            if k == 'memberUid':
                mem.append(v)
            elif k == 'member':
                mem.append(v.split(',')[0].split('=')[-1])
            else:
                d.setdefault(k, v)
        if d.get('cn'):
            res.append({'nom': d['cn'], 'membres': mem})
    return res


# ------------------------------------------------------------------ écriture
def lecture_seule(cfg):
    return mode(cfg) == 'distant'


def creer_utilisateur(cfg, nom, complet, mail, mdp, grps):
    nom = nom_ok(nom)
    mdp_ok(cfg, mdp)
    m = mode(cfg)
    if m == 'distant':
        raise Invalide('Annuaire distant : créez les comptes sur le NAS ou le contrôleur de domaine.')
    if m == 'ad':
        prenom, _, nomf = (complet or '').partition(' ')
        cmd = ['samba-tool', 'user', 'create', nom, mdp] + (['--given-name', prenom] if prenom else []) + (['--surname', nomf] if nomf else []) + (
            ['--mail-address', mail] if mail else [])
        rc, out = run(cmd, timeout=60)
        if rc != 0:
            raise Invalide('samba-tool : ' + out[-300:])
        for g in grps:
            run(['samba-tool', 'group', 'addmembers', g, nom], timeout=30)
        return
    shell = '/bin/bash' if cfg['modules']['annuaire']['reglages'].get('shell') == 'oui' else '/usr/sbin/nologin'
    rc, out = run(['useradd', '-m', '-s', shell, '-c', (complet or '').replace(':', ' ')[:80], nom], timeout=30)
    if rc != 0:
        raise Invalide('useradd : ' + out[-300:])
    definir_mdp(cfg, nom, mdp)
    for g in grps:
        run(['gpasswd', '-a', nom, g], timeout=20)


def definir_mdp(cfg, nom, mdp):
    mdp_ok(cfg, mdp)
    if mode(cfg) == 'ad':
        rc, out = run(['samba-tool', 'user', 'setpassword', nom, '--newpassword=' + mdp], timeout=30)
    else:
        rc, out = run(['chpasswd'], inp='%s:%s\n' % (nom, mdp), timeout=20)
        if rc == 0:
            rc, out = run(['smbpasswd', '-a', '-s', nom], inp='%s\n%s\n' % (mdp, mdp), timeout=20)
            if rc == 127:
                rc = 0
    if rc != 0:
        raise Invalide('Mot de passe non modifié : ' + out[-300:])


def supprimer_utilisateur(cfg, nom):
    nom = nom_ok(nom)
    if mode(cfg) == 'ad':
        rc, out = run(['samba-tool', 'user', 'delete', nom], timeout=30)
    else:
        run(['smbpasswd', '-x', nom], timeout=20)
        rc, out = run(['userdel', nom], timeout=30)
    if rc != 0:
        raise Invalide(out[-300:])


def basculer_utilisateur(cfg, nom, actif):
    nom = nom_ok(nom)
    if mode(cfg) == 'ad':
        rc, out = run(['samba-tool', 'user', 'enable' if actif else 'disable', nom], timeout=30)
    else:
        rc, out = run(['usermod', '-U' if actif else '-L', nom], timeout=20)
        run(['smbpasswd', '-e' if actif else '-d', nom], timeout=20)
    if rc != 0:
        raise Invalide(out[-300:])


def creer_groupe(cfg, nom):
    nom = nom_ok(nom, 'Groupe')
    rc, out = run(['samba-tool', 'group', 'add', nom] if mode(cfg) == 'ad' else ['groupadd', nom], timeout=30)
    if rc != 0:
        raise Invalide(out[-300:])


def supprimer_groupe(cfg, nom):
    rc, out = run(['samba-tool', 'group', 'delete', nom] if mode(cfg) == 'ad' else ['groupdel', nom_ok(nom, 'Groupe')], timeout=30)
    if rc != 0:
        raise Invalide(out[-300:])


def membres(cfg, groupe, nom, ajouter=True):
    if mode(cfg) == 'ad':
        rc, out = run(['samba-tool', 'group', 'addmembers' if ajouter else 'removemembers', groupe, nom], timeout=30)
    else:
        rc, out = run(['gpasswd', '-a' if ajouter else '-d', nom_ok(nom), nom_ok(groupe, 'Groupe')], timeout=20)
    if rc != 0:
        raise Invalide(out[-300:])


# ------------------------------------------------------------------ contrôleur de domaine
def etapes_provision(cfg, mdp_admin):
    """Transforme le serveur en contrôleur de domaine Active Directory (Samba AD DC)."""
    r = cfg['modules']['annuaire']['reglages']
    realm = (r.get('realm') or '').lower()
    netbios = (r.get('netbios') or realm.split('.')[0]).upper()[:15]
    if not re.match(r'^[a-z0-9-]+(\.[a-z0-9-]+)+$', realm):
        raise Invalide('Domaine Active Directory invalide : par exemple ad.inframcie.fr.')
    if not re.match(r'^[A-Z0-9-]{1,15}$', netbios):
        raise Invalide('Nom NetBIOS invalide : 15 caractères maximum, lettres et chiffres.')
    if len(mdp_admin) < 8 or not (re.search(r'[A-Z]', mdp_admin) and re.search(r'[a-z]', mdp_admin) and re.search(r'\d', mdp_admin)):
        raise Invalide('Mot de passe « Administrator » : 8 caractères au moins, majuscules, minuscules et chiffres (règle Active Directory).')
    z = gen.zones(cfg)
    ifs = ' '.join(['lo'] + [i for i in z['vert'] if i not in gen.VPN_IFS])
    fw = (gen.separer(cfg['serveur'].get('dns_amont')) or ['1.1.1.1'])[0]
    if fw in ('127.0.0.1', '::1'):
        fw = '1.1.1.1'
    return [
        ('paquets du contrôleur de domaine', ['apt-get', 'install', '-y', '-q', 'samba-ad-dc', 'krb5-user', 'winbind', 'libnss-winbind', 'libpam-winbind', 'smbclient'], APT_ENV),
        ('arrêt des services Samba autonomes', ['systemctl', 'disable', '--now', 'smbd', 'nmbd', 'winbind'], None),
        ('arrêt du DNS local (Samba sera le DNS du domaine)', ['systemctl', 'stop', 'dnsmasq'], None),
        ('ancien smb.conf mis de côté', ['sh', '-c', 'mv -f /etc/samba/smb.conf /etc/samba/smb.conf.avant-ad 2>/dev/null; true'], None),
        ('provisionnement du domaine %s (%s)' % (realm, netbios), ['samba-tool', 'domain', 'provision', '--use-rfc2307', '--realm=' + realm.upper(),
                                                                    '--domain=' + netbios, '--server-role=dc', '--dns-backend=SAMBA_INTERNAL',
                                                                    '--adminpass=' + mdp_admin, '--option=dns forwarder = ' + fw,
                                                                    '--option=interfaces = ' + ifs, '--option=bind interfaces only = yes'], None),
        ('Kerberos', ['cp', '-f', '/var/lib/samba/private/krb5.conf', '/etc/krb5.conf'], None),
        ('démarrage de samba-ad-dc', ['sh', '-c', 'systemctl unmask samba-ad-dc && systemctl enable --now samba-ad-dc'], None),
        ('test', ['sh', '-c', 'sleep 5; smbclient -L localhost -N | head -n 20'], None),
    ]


def etapes_jonction(cfg, admin, mdp):
    """Membre d'un Active Directory existant (annuaire distant)."""
    return [('paquets', ['apt-get', 'install', '-y', '-q', 'winbind', 'libnss-winbind', 'libpam-winbind', 'krb5-user', 'samba'], APT_ENV),
            ('jonction au domaine', ['net', 'ads', 'join', '-U', '%s%%%s' % (admin, mdp)], None),
            ('winbind', ['systemctl', 'restart', 'winbind', 'smbd'], None),
            ('test', ['wbinfo', '-u'], None)]


def test_ldap(cfg):
    try:
        u = ldap_utilisateurs(cfg)
        return True, '%d comptes lus dans l\'annuaire distant.' % len(u)
    except Invalide as ex:
        return False, str(ex)


