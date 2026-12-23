# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server — Copyright (C) 2026 Serge Martins (Martins & Cie) — https://github.com/mcie-project/mcie-server
"""MCIE Server : configuration, validation, exécution de commandes, tâches, mots de passe, 2FA, audit."""
import base64, copy, hashlib, hmac, json, os, re, secrets, shlex, shutil, struct, subprocess, threading, time

VERSION = '2.0.0'
NOM = 'MCIE Server'
ROOT = os.environ.get('MCIESERVER_ROOT', '')
DRY = os.environ.get('MCIESERVER_DRY') == '1'
DEPOT = 'https://github.com/mcie-project/mcie-server'


def P(p):
    """Chemin réel (préfixé par MCIESERVER_ROOT pour les essais hors système)."""
    return ROOT + p if ROOT and p.startswith('/') else p


CONF_DIR = P('/etc/mcie-server')
CONF = CONF_DIR + '/config.json'
DATA_DIR = P('/var/lib/mcie-server')
SNAP_DIR = DATA_DIR + '/instantanes'
AUDIT = DATA_DIR + '/audit.log'
ACME_DIR = DATA_DIR + '/acme'
TLS_DIR = '/etc/ssl/mcie-server'

# Ports MCIE (même logique que MCIE Mail : tout dans la plage 10xxx, sauf les services standards)
PORTS_DEFAUT = {'admin': 10990}
PORTS_LIB = [('admin', 'MCIE Server Administration (HTTPS)')]

DEFAULT = {
    'version': VERSION,
    'serveur': {'hostname': '', 'domaine': '', 'organisation': 'Martins & Cie', 'ville': 'Dourdan', 'pays': 'FR',
                'dns_amont': '192.168.0.2, 1.1.1.1', 'fuseau': 'Europe/Paris', 'ntp_amont': 'pool.ntp.org',
                'email_alertes': '', 'smarthost': '', 'smarthost_port': 587, 'smarthost_user': '', 'smarthost_mdp': '',
                'email_le': '', 'cert_mode': 'autosigne', 'ssh_port': 22, 'ssh_root': 'oui', 'ssh_mdp': True,
                'journal_max_mo': 1000},
    'admin': {'port': 10990, 'reseaux_confiance': '192.168.0.0/16, 10.0.0.0/8, 172.16.0.0/12', 'session_min': 60},
    'admins': [],
    'reseau': {'interfaces': [], 'routes': [], 'appliquer_reseau': False},
    'modules': {},      # nom -> {'actif': bool, 'reglages': {...}, 'listes': {...}}
    'etat': {'applique_le': '', 'modifie': False, 'installe_le': ''},
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


_cfg_lock = threading.Lock()


def load_cfg():
    try:
        with open(CONF, encoding='utf-8') as f:
            brut = json.load(f)
    except (OSError, ValueError):
        brut = {}
    cfg = _merge(DEFAULT, brut)
    from . import modules
    modules.completer(cfg)
    return cfg


def save_cfg(cfg):
    with _cfg_lock:
        os.makedirs(CONF_DIR, exist_ok=True)
        cfg['version'] = VERSION
        tmp = CONF + '.tmp'
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, CONF)


def port(cfg, nom):
    if nom == 'admin':
        return int(cfg['admin'].get('port') or 10990)
    return PORTS_DEFAUT.get(nom, 0)


# ------------------------------------------------------------------ validation
RE_CTRL = re.compile(r'[\x00-\x1f\x7f]')
RE_HOST = re.compile(r'^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$')
RE_FQDN = re.compile(r'^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$')
RE_NOM = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
RE_IFACE = re.compile(r'^[a-z][a-z0-9._-]{0,14}$')
RE_MAC = re.compile(r'^([0-9a-f]{2}:){5}[0-9a-f]{2}$')
RE_CHEMIN = re.compile(r'^/[A-Za-z0-9._/ -]{0,250}$')


class Invalide(Exception):
    pass


def propre(s, nom, maxi=512, vide=True):
    s = (s or '').strip()
    if not s and not vide:
        raise Invalide('%s : obligatoire.' % nom)
    if len(s) > maxi or RE_CTRL.search(s):
        raise Invalide('%s : valeur invalide.' % nom)
    return s


def ip_ok(s, nom, cidr=False, v6=True):
    import ipaddress
    s = (s or '').strip()
    try:
        if cidr:
            n = ipaddress.ip_network(s, strict=False)
            if n.version == 6 and not v6:
                raise ValueError
            return str(n) if '/' in s else s
        a = ipaddress.ip_address(s)
        if a.version == 6 and not v6:
            raise ValueError
        return str(a)
    except ValueError:
        raise Invalide('%s : adresse %s invalide (« %s »).' % (nom, 'réseau (ex. 192.168.1.0/24)' if cidr else 'IP', s))


def liste_cidr(texte, nom):
    out = []
    for x in re.split(r'[\s,;]+', texte or ''):
        if x:
            out.append(ip_ok(x, nom, cidr=True))
    return out


def valider(typ, val, nom, choix=None, mini=None, maxi=None, vide=True):
    """Valide une valeur saisie selon son type ; renvoie la valeur normalisée."""
    if typ == 'bool':
        return bool(val) and val not in ('0', 'non', 'false')
    v = propre(val if isinstance(val, str) else str(val if val is not None else ''), nom, 4000 if typ == 'texte_long' else 512, vide)
    if v == '' and vide:
        return '' if typ != 'entier' else (mini if mini is not None else 0)
    if typ in ('texte', 'texte_long', 'mdp'):
        return v
    if typ == 'entier':
        try:
            n = int(v)
        except ValueError:
            raise Invalide('%s : nombre entier attendu.' % nom)
        if (mini is not None and n < mini) or (maxi is not None and n > maxi):
            raise Invalide('%s : entre %s et %s.' % (nom, mini, maxi))
        return n
    if typ == 'port':
        return valider('entier', v, nom, mini=1, maxi=65535)
    if typ == 'ports':
        for x in re.split(r'[\s,]+', v):
            if x and not re.match(r'^\d{1,5}(-\d{1,5})?$', x):
                raise Invalide('%s : ports invalides (ex. 80, 443, 8000-8100).' % nom)
        return ', '.join(x for x in re.split(r'[\s,]+', v) if x)
    if typ == 'ip':
        return ip_ok(v, nom)
    if typ == 'ip4':
        return ip_ok(v, nom, v6=False)
    if typ == 'cidr':
        return ip_ok(v, nom, cidr=True)
    if typ == 'cidrs':
        return ', '.join(liste_cidr(v, nom))
    if typ == 'ips':
        return ', '.join(ip_ok(x, nom) for x in re.split(r'[\s,;]+', v) if x)
    if typ == 'hote':
        v = v.lower()
        if not RE_HOST.match(v):
            raise Invalide('%s : nom d\'hôte invalide.' % nom)
        return v
    if typ == 'fqdn':
        v = v.lower()
        if not RE_FQDN.match(v):
            raise Invalide('%s : nom complet invalide (ex. serveur.inframcie.fr).' % nom)
        return v
    if typ == 'fqdns':
        return ', '.join(valider('fqdn', x, nom) for x in re.split(r'[\s,;]+', v) if x)
    if typ == 'nom':
        if not RE_NOM.match(v):
            raise Invalide('%s : lettres, chiffres, point, tiret ou souligné (64 max.), sans espace.' % nom)
        return v
    if typ == 'iface':
        if not RE_IFACE.match(v):
            raise Invalide('%s : nom d\'interface invalide (ex. enp1s0).' % nom)
        return v
    if typ == 'mac':
        v = v.lower().replace('-', ':')
        if not RE_MAC.match(v):
            raise Invalide('%s : adresse MAC invalide (ex. 00:11:22:33:44:55).' % nom)
        return v
    if typ == 'chemin':
        if not RE_CHEMIN.match(v) or '/../' in v + '/' or v.endswith('/..'):
            raise Invalide('%s : chemin absolu invalide.' % nom)
        return v.rstrip('/') or '/'
    if typ == 'email':
        if not re.match(r'^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$', v):
            raise Invalide('%s : adresse e-mail invalide.' % nom)
        return v
    if typ == 'url':
        if not re.match(r'^https?://[A-Za-z0-9.\-]+(:\d{1,5})?(/[^\s"\'<>]*)?$', v):
            raise Invalide('%s : adresse web invalide (http://… ou https://…).' % nom)
        return v
    if typ == 'choix':
        cles = [c[0] if isinstance(c, (list, tuple)) else c for c in (choix or [])]
        if v not in cles:
            raise Invalide('%s : choix invalide.' % nom)
        return v
    if typ == 'domaines':
        out = []
        for x in re.split(r'[\s,;]+', v.lower()):
            if not x:
                continue
            x = x.lstrip('.')
            if not RE_HOST.match(x):
                raise Invalide('%s : domaine invalide « %s ».' % (nom, x))
            out.append(x)
        return '\n'.join(out)
    return v


# ------------------------------------------------------------------ exécution de commandes
DRYLOG = []


def run(cmd, inp=None, timeout=120, ro=False, env=None):
    """Exécute une commande (liste, jamais de shell). ro=True : lecture seule, toujours exécutée."""
    if DRY and not ro:
        DRYLOG.append(' '.join(shlex.quote(c) for c in cmd))
        return 0, '(simulation) ' + ' '.join(shlex.quote(c) for c in cmd)
    e = dict(os.environ)
    e.update(env or {})
    try:
        r = subprocess.run(cmd, input=inp, capture_output=True, text=True, timeout=timeout, env=e)
        return r.returncode, (r.stdout + r.stderr).strip()
    except FileNotFoundError:
        return 127, 'commande introuvable : ' + cmd[0]
    except subprocess.TimeoutExpired:
        return 124, 'délai dépassé : ' + cmd[0]
    except OSError as ex:
        return 1, expliquer(ex)


AIDES_ERRNO = {
    5: 'Erreur d\'entrée/sortie du disque (errno 5) : vérifiez « sudo dmesg | grep -i error », puis lancez « sudo mcie-reparer ».',
    13: 'Permission refusée (errno 13) : MCIE Server doit tourner en root (service mcie-server-admin) ; lancez « sudo mcie-reparer ».',
    28: 'Disque plein (errno 28) : libérez de la place (« df -h », « sudo journalctl --vacuum-size=100M »).',
    30: 'Système de fichiers en lecture seule (errno 30) : vérifiez le disque (« sudo dmesg | tail -50 »), puis redémarrez.',
}


def expliquer(ex):
    n = getattr(ex, 'errno', None)
    base = str(ex) or ex.__class__.__name__
    return base + (' — ' + AIDES_ERRNO[n] if n in AIDES_ERRNO else '')


def pkg_installe(nom):
    rc, out = run(['dpkg-query', '-W', '-f=${Status}', nom], ro=True, timeout=10)
    return rc == 0 and 'install ok installed' in out


def svc_etat(nom):
    if DRY and ROOT:
        return 'active'
    rc, out = run(['systemctl', 'is-active', nom], ro=True, timeout=10)
    return out.splitlines()[-1] if out else 'inconnu'


def svc_active_au_demarrage(nom):
    rc, out = run(['systemctl', 'is-enabled', nom], ro=True, timeout=10)
    return (out.splitlines() or ['inconnu'])[-1]


def lire(chemin, defaut=''):
    try:
        with open(P(chemin), encoding='utf-8') as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return defaut


def ecrire_atomique(chemin, contenu, mode=0o644, prop='root', grp='root', brut=False):
    """Écrit un fichier de façon atomique ; garde l'original de la distribution une seule fois (.avant-mcie)."""
    p = P(chemin)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    # pas de copie pour les fichiers propres à MCIE Server (secrets compris) : il n'y a pas d'original de la distribution
    if os.path.exists(p) and not os.path.exists(p + '.avant-mcie') and not os.path.islink(p) and not chemin.startswith('/etc/mcie-server/'):
        try:
            shutil.copy2(p, p + '.avant-mcie')
        except OSError:
            pass
    tmp = p + '.mcie-tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, 'wb' if brut else 'w', **({} if brut else {'encoding': 'utf-8'})) as fh:
        fh.write(contenu)
    os.chmod(tmp, mode)
    if not ROOT and not DRY:
        try:
            shutil.chown(tmp, prop, grp)
        except (LookupError, PermissionError, OSError):
            pass
    os.replace(tmp, p)


# ------------------------------------------------------------------ tâches longues (installation de modules…)
JOBS = {}
_job_lock = threading.Lock()


def job_start(nom, etapes):
    """etapes : liste de (libellé, commande | callable, env). Exécutées l'une après l'autre dans un fil."""
    with _job_lock:
        j = JOBS.get(nom)
        if j and j['etat'] == 'en cours':
            return False
        JOBS[nom] = {'etat': 'en cours', 'log': '', 't': time.time()}

    def travail():
        j = JOBS[nom]
        ok = True
        for lib, cmd, env in etapes:
            j['log'] += '\n$ %s\n' % lib
            if callable(cmd):
                try:
                    j['log'] += str(cmd()) + '\n'
                except Exception as ex:  # noqa
                    j['log'] += 'Erreur : %s\n' % expliquer(ex)
                    ok = False
                    break
                continue
            rc, out = run(cmd, timeout=3600, env=env)
            j['log'] += out + '\n'
            if rc != 0:
                j['log'] += '[code %s]\n' % rc
                ok = False
                break
        j['etat'] = 'terminé' if ok else 'erreur'
    threading.Thread(target=travail, daemon=True).start()
    return True


APT_ENV = {'DEBIAN_FRONTEND': 'noninteractive', 'UCF_FORCE_CONFFOLD': '1'}   # ucf : garder les fichiers écrits par MCIE Server (Tomcat…)


# ------------------------------------------------------------------ mots de passe, 2FA, audit
def hash_admin(pw, salt=None, n=300000):
    salt = salt or secrets.token_hex(16)
    return 'pbkdf2$%d$%s$%s' % (n, salt, hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), n).hex())


def check_admin(pw, stored):
    try:
        _, n, salt, h = stored.split('$')
        return hmac.compare_digest(hash_admin(pw, salt, int(n)).split('$')[3], h)
    except (ValueError, AttributeError):
        return False


def totp_nouveau():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip('=')


def totp_code(secret, t=None):
    cle = base64.b32decode(secret + '=' * (-len(secret) % 8))
    c = struct.pack('>Q', int((t or time.time()) // 30))
    h = hmac.new(cle, c, 'sha1').digest()
    o = h[-1] & 15
    return '%06d' % ((struct.unpack('>I', h[o:o + 4])[0] & 0x7fffffff) % 1000000)


def totp_ok(secret, code):
    code = re.sub(r'\D', '', code or '')
    if len(code) != 6:
        return False
    t = time.time()
    return any(hmac.compare_digest(totp_code(secret, t + d * 30), code) for d in (-1, 0, 1))


def audit(user, action, detail=''):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(AUDIT, 'a', encoding='utf-8') as f:
            f.write('%s\t%s\t%s\t%s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), user, action, RE_CTRL.sub(' ', str(detail))[:400]))
    except OSError:
        pass


def audit_lire(n=300):
    try:
        with open(AUDIT, encoding='utf-8') as f:
            lignes = f.read().splitlines()[-n:]
    except OSError:
        return []
    return [l.split('\t', 3) + [''] * (4 - len(l.split('\t', 3))) for l in reversed(lignes)]


def mdp_aleatoire(n=16):
    alpha = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'
    return ''.join(secrets.choice(alpha) for _ in range(n))
