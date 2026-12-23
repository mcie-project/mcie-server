# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : serveur web d'administration (HTTPS, sessions, CSRF, 2FA, limitation des tentatives, réseaux de confiance, alertes)."""
import hmac, ipaddress, json, os, re, secrets, smtplib, ssl, sys, threading, time, urllib.parse
from email.message import EmailMessage
from email.parser import BytesParser
from email import policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import checks, gen, pages
from .core import DRY, JOBS, P, ROOT, VERSION, Invalide, audit, check_admin, expliquer, hash_admin, load_cfg, run, save_cfg, totp_ok
from .ui import CSS, JS, e, page, page_login, page_premiere

SESSIONS, ECHECS = {}, {}
_lock = threading.Lock()


class Req:
    redemarrer = False


def ip_autorisee(ip, cfg):
    """Portail visible depuis : la machine elle-même, les réseaux de confiance et la zone verte (VPN compris)."""
    if DRY:
        return True
    try:
        a = ipaddress.ip_address(ip.replace('::ffff:', ''))
    except ValueError:
        return False
    if a.is_loopback:
        return True
    nets = gen.confiance(cfg) + gen.reseaux(cfg, 'vert')
    for n in nets:
        try:
            if a in ipaddress.ip_network(n, strict=False):
                return True
        except ValueError:
            continue
    return False


def lire_multipart(ctype, brut):
    msg = BytesParser(policy=policy.HTTP).parsebytes(b'Content-Type: ' + ctype.encode() + b'\r\n\r\n' + brut)
    form, fichiers = {}, {}
    for part in msg.iter_parts():
        nom = part.get_param('name', header='content-disposition')
        if not nom:
            continue
        data = part.get_payload(decode=True) or b''
        if part.get_filename() is not None:
            fichiers[nom] = data
        else:
            form[nom] = data.decode('utf-8', 'replace')
    return form, fichiers


class Handler(BaseHTTPRequestHandler):
    server_version = 'MCIEServer'
    sys_version = ''

    def log_message(self, fmt, *args):
        sys.stderr.write('%s %s\n' % (self.client_address[0], fmt % args))

    def entetes(self, code, ctype='text/html; charset=utf-8', extra=()):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; "
                                                    "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        if self.server.tls:
            self.send_header('Strict-Transport-Security', 'max-age=31536000')
        for k, v in extra:
            self.send_header(k, v)

    def envoyer(self, code, corps, ctype='text/html; charset=utf-8', extra=()):
        data = corps.encode('utf-8') if isinstance(corps, str) else corps
        self.entetes(code, ctype, extra)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def rediriger(self, url, extra=()):
        self.entetes(303, extra=[('Location', url)] + list(extra))
        self.send_header('Content-Length', '0')
        self.end_headers()

    def session(self, cfg):
        m = re.search(r'(?:^|;\s*)mcies_sid=([A-Za-z0-9_\-]{20,80})', self.headers.get('Cookie', ''))
        if not m:
            return None
        with _lock:
            s = SESSIONS.get(m.group(1))
            if s and s['exp'] > time.time() and s['ip'] == self.client_address[0]:
                s['exp'] = time.time() + int(cfg['admin'].get('session_min') or 60) * 60
                s['sid'] = m.group(1)
                return s
            SESSIONS.pop(m.group(1), None)
        return None

    def cookie(self, sid, age):
        return ('Set-Cookie', 'mcies_sid=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d%s' % (sid, age, '; Secure' if self.server.tls else ''))

    def meme_origine(self):
        sf = self.headers.get('Sec-Fetch-Site')
        if sf:
            return sf in ('same-origin', 'none')
        o = self.headers.get('Origin') or self.headers.get('Referer') or ''
        return not o or urllib.parse.urlparse(o).netloc == self.headers.get('Host', '')

    def defaut(self, cfg):
        return any(a.get('defaut') for a in cfg['admins'])

    # ------------------------------------------------------------------ GET
    def do_GET(self):
        cfg = load_cfg()
        ip = self.client_address[0]
        if not ip_autorisee(ip, cfg):
            return self.envoyer(403, 'Accès refusé depuis cette adresse (réseaux de confiance : Réglages du serveur).')
        u = urllib.parse.urlparse(self.path)
        if u.path == '/static/app.css':
            return self.envoyer(200, CSS, 'text/css; charset=utf-8')
        if u.path == '/static/app.js':
            return self.envoyer(200, JS, 'application/javascript; charset=utf-8')
        s = self.session(cfg)
        if not s:
            return self.envoyer(200, page_login(defaut=self.defaut(cfg)))
        if s.get('premiere'):
            if u.path != '/premiere-connexion':
                return self.rediriger('/premiere-connexion')
            return self.envoyer(200, page_premiere(s))
        if u.path == '/premiere-connexion':
            return self.rediriger('/')
        q = Req()
        q.cfg, q.sess, q.user, q.ip, q.chemin = cfg, s, s['user'], ip, u.path
        q.query = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        q.flash = s.pop('flash', [])
        if u.path == '/api/job':
            return self.envoyer(200, json.dumps(JOBS.get(q.query.get('nom', ''), {'etat': 'aucune tâche', 'log': ''})), 'application/json')
        m = re.match(r'^/telecharger/(wg|ovpn)/([A-Za-z0-9._-]{1,64})$', u.path)
        if m:
            return self.telecharger(q, m.group(1), m.group(2))
        m = re.match(r'^/doc/([A-Za-z0-9._-]+\.(pdf|html))$', u.path)
        if m:
            f = P(pages.DOC_DIR + '/' + m.group(1))
            if not os.path.isfile(f):
                return self.envoyer(404, 'Guide introuvable')
            with open(f, 'rb') as fh:
                return self.envoyer(200, fh.read(), 'application/pdf' if m.group(2) == 'pdf' else 'text/html; charset=utf-8')
        fn = pages.PAGES.get(u.path)
        if not fn and re.match(r'^/m/[a-z0-9_]+$', u.path):
            fn = lambda q: pages.p_module(q, u.path[3:])  # noqa
        corps = None
        try:
            corps = fn(q) if fn else None
        except Exception as ex:  # noqa
            sys.stderr.write('Erreur page %s : %r\n' % (u.path, ex))
            corps = page('Erreur', '<div class="card"><p class="ko">Une erreur est survenue : %s</p><p class="help">Diagnostic : <code>sudo mcie-reparer</code> '
                         'puis <code>sudo mcie-rapport</code>.</p></div>' % e(expliquer(ex)), '', s)
        if corps is None:
            return self.envoyer(404, page('Introuvable', '<div class="card"><p>Page introuvable.</p></div>', '', s))
        self.envoyer(200, corps)

    def telecharger(self, q, typ, nom):
        lst = q.cfg['modules']['vpn']['listes'].get('pairs' if typ == 'wg' else 'clients_ovpn', [])
        el = next((x for x in lst if x['nom'] == nom), None)
        if not el:
            return self.envoyer(404, 'Inconnu')
        try:
            txt = gen.wg_client(q.cfg, el) if typ == 'wg' else gen.ovpn_client(q.cfg, nom)
        except Exception as ex:  # noqa
            return self.envoyer(500, 'Configuration indisponible (appliquez d\'abord la configuration) : %s' % ex, 'text/plain; charset=utf-8')
        audit(q.user, 'configuration VPN téléchargée', nom)
        return self.envoyer(200, txt, 'application/octet-stream', [('Content-Disposition', 'attachment; filename="%s.%s"' % (nom, 'conf' if typ == 'wg' else 'ovpn'))])

    # ------------------------------------------------------------------ POST
    def do_POST(self):
        cfg = load_cfg()
        ip = self.client_address[0]
        if not ip_autorisee(ip, cfg):
            return self.envoyer(403, 'Accès refusé depuis cette adresse.')
        u = urllib.parse.urlparse(self.path)
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            n = 0
        if not 0 <= n <= 20_000_000:
            return self.envoyer(413, 'Trop volumineux')
        brut = self.rfile.read(n)
        if not self.meme_origine():
            return self.envoyer(403, 'Origine refusée')
        ctype = self.headers.get('Content-Type') or ''
        fichiers = {}
        if ctype.startswith('multipart/form-data'):
            try:
                form, fichiers = lire_multipart(ctype, brut)
            except Exception:  # noqa
                return self.envoyer(400, 'Formulaire illisible')
        else:
            form = {k: v[0] for k, v in urllib.parse.parse_qs(brut.decode('utf-8', 'replace'), keep_blank_values=True).items()}
        if u.path == '/login':
            return self.connexion(cfg, ip, form)
        s = self.session(cfg)
        if not s:
            return self.envoyer(401, page_login('Session expirée.', defaut=self.defaut(cfg)))
        if not hmac.compare_digest(form.get('csrf', ''), s['csrf']):
            return self.envoyer(403, 'Jeton de sécurité invalide : rechargez la page.')
        if u.path == '/logout':
            with _lock:
                SESSIONS.pop(s['sid'], None)
            return self.rediriger('/', [self.cookie('x', 0)])
        if u.path == '/premiere-connexion':
            return self.premiere_connexion(cfg, s, form)
        if s.get('premiere'):
            return self.rediriger('/premiere-connexion')
        q = Req()
        q.cfg, q.sess, q.user, q.ip, q.chemin, q.f, q.files, q.query = cfg, s, s['user'], ip, u.path, form, fichiers, {}
        fn = pages.ACTIONS.get(u.path)
        if not fn and re.match(r'^/m/[a-z0-9_]+$', u.path):
            fn = lambda q: pages.a_module(q, u.path[3:])  # noqa
        if not fn:
            return self.envoyer(404, 'Action introuvable')
        try:
            res = fn(q)
        except Invalide as ex:
            res = [(False, str(ex))]
        except Exception as ex:  # noqa
            sys.stderr.write('Erreur action %s : %r\n' % (u.path, ex))
            res = [(False, 'Erreur interne : %s' % expliquer(ex))]
        s['flash'] = res
        if q.redemarrer and not DRY:
            run(['systemd-run', '--on-active=3', '--unit=mcie-redemarrage-portail', 'systemctl', 'restart', 'mcie-server-admin'], timeout=15)
        self.rediriger(u.path)

    def connexion(self, cfg, ip, form):
        now = time.time()
        ECHECS[ip] = [t for t in ECHECS.get(ip, []) if now - t < 300]
        if len(ECHECS[ip]) >= 5:
            sys.stderr.write('MCIE-ECHEC-CONNEXION ip=%s (trop de tentatives)\n' % ip)
            return self.envoyer(429, page_login('Trop de tentatives : réessayez dans 5 minutes.', defaut=self.defaut(cfg)))
        user = form.get('user', '').strip().lower()
        adm = next((a for a in cfg['admins'] if hmac.compare_digest(a['user'], user)), None)
        ok = bool(adm and check_admin(form.get('mdp', ''), adm['hash']))
        if ok and adm.get('totp') and not totp_ok(adm['totp'], form.get('code', '')):
            ok = False
        if ok:
            sid = secrets.token_urlsafe(32)
            mn = int(cfg['admin'].get('session_min') or 60)
            with _lock:
                SESSIONS[sid] = {'csrf': secrets.token_urlsafe(24), 'exp': now + mn * 60, 'flash': [], 'user': adm['user'], 'ip': ip}
                if adm.get('premiere') or adm.get('defaut'):
                    SESSIONS[sid].update(premiere=True, defaut=bool(adm.get('defaut')))
            audit(adm['user'], 'connexion', ip)
            return self.rediriger('/premiere-connexion' if (adm.get('premiere') or adm.get('defaut')) else '/', [self.cookie(sid, mn * 60)])
        ECHECS[ip].append(now)
        audit(user or '?', 'échec de connexion', ip)
        # ligne lue par fail2ban (prison mcie-admin)
        sys.stderr.write('MCIE-ECHEC-CONNEXION ip=%s utilisateur=%s\n' % (ip, re.sub(r'[^\w.@-]', '', user)[:40]))
        time.sleep(1)
        return self.envoyer(401, page_login('Identifiant, mot de passe ou code incorrect.', defaut=self.defaut(cfg)))

    def premiere_connexion(self, cfg, s, form):
        adm = next((a for a in cfg['admins'] if a['user'] == s['user']), None)
        if not adm:
            return self.rediriger('/')
        if form.get('do') == 'garder':
            if adm.get('defaut'):
                return self.envoyer(400, page_premiere(s, 'Le mot de passe initial « admin » doit être changé.'))
            adm['premiere'] = False
            save_cfg(cfg)
            s.pop('premiere', None)
            s['flash'] = [(True, 'Mot de passe conservé.')]
            return self.rediriger('/')
        p1, p2 = form.get('nouveau', ''), form.get('confirm', '')
        err = ''
        if len(p1) < 12:
            err = 'Le nouveau mot de passe doit contenir au moins 12 caractères.'
        elif p1 != p2:
            err = 'Les deux mots de passe saisis sont différents.'
        elif p1.lower() in ('admin', 'administrateur', 'motdepasse', 'password', 'adminadminadmin'):
            err = 'Ce mot de passe est trop facile à deviner.'
        elif check_admin(p1, adm['hash']):
            err = 'C\'est le mot de passe actuel : choisissez-en un autre.'
        if err:
            return self.envoyer(400, page_premiere(s, err))
        adm['hash'], adm['premiere'], adm['defaut'] = hash_admin(p1), False, False
        save_cfg(cfg)
        s.pop('premiere', None)
        s.pop('defaut', None)
        audit(s['user'], 'première connexion : mot de passe changé')
        s['flash'] = [(True, 'Nouveau mot de passe enregistré. Prochaine étape : l\'assistant de démarrage.')]
        return self.rediriger('/assistant')


class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    tls = False


# ------------------------------------------------------------------ alertes
def envoyer_alerte(cfg, sujet, corps):
    s = cfg['serveur']
    dest = s.get('email_alertes')
    if not dest:
        return False, 'Aucune adresse d\'alerte (Réglages du serveur).'
    if DRY:
        return True, '(simulation) alerte envoyée à %s' % dest
    msg = EmailMessage()
    msg['From'] = 'mcie-server@' + (gen.fqdn(cfg) or 'localhost')
    msg['To'], msg['Subject'] = dest, '[MCIE Server %s] %s' % (gen.nom_court(cfg), sujet)
    msg.set_content(corps + '\n\n-- \nMCIE Server %s · %s\n' % (VERSION, gen.fqdn(cfg)))
    try:
        hote = s.get('smarthost') or '127.0.0.1'
        p = int(s.get('smarthost_port') or 25) if s.get('smarthost') else 25
        with smtplib.SMTP(hote, p, timeout=20) as c:
            if s.get('smarthost'):
                c.starttls(context=ssl.create_default_context())
                if s.get('smarthost_user'):
                    c.login(s['smarthost_user'], s.get('smarthost_mdp', ''))
            c.send_message(msg)
        return True, 'Alerte envoyée à %s.' % dest
    except Exception as ex:  # noqa
        return False, 'Alerte non envoyée : %s' % ex


def surveillance():
    """Toutes les 10 minutes : diagnostic ; alerte par e-mail si un problème apparaît (puis toutes les 6 h)."""
    dernier = {}
    while True:
        time.sleep(600)
        try:
            cfg = load_cfg()
            if not cfg['etat'].get('applique_le'):
                continue
            pb = ['%s — %s' % (r, t) for r, st, t, d, c in checks.diagnostic(cfg) if st == 'ko']
            cle = '|'.join(pb)
            if pb and (cle != dernier.get('cle') or time.time() - dernier.get('t', 0) > 6 * 3600):
                ok, _ = envoyer_alerte(cfg, 'problème détecté', 'Constats :\n- ' + '\n- '.join(pb) + '\n\nDiagnostic : https://%s:%d/diagnostic' % (
                    gen.fqdn(cfg), int(cfg['admin'].get('port') or 10990)))
                if ok:
                    dernier = {'cle': cle, 't': time.time()}
            elif not pb:
                dernier = {}
        except Exception as ex:  # noqa
            sys.stderr.write('Surveillance : %r\n' % ex)


def demarrer(bind, port_admin, cert, key, tls=True):
    srv = Serveur((bind, port_admin), Handler)
    if tls:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(cert, key)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        srv.tls = True
    if not DRY:
        threading.Thread(target=surveillance, daemon=True).start()
    print('MCIE Server %s : %s://%s:%d%s' % (VERSION, 'https' if srv.tls else 'http', bind, port_admin, ' (simulation, racine %s)' % ROOT if DRY else ''), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
