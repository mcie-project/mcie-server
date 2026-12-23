# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : pages du portail d'administration et actions (POST)."""
import json, os, re, time, urllib.request

from . import apply, certificats, checks, comptes, gen, modules as M, systeme
from .core import (DEPOT, JOBS, P, VERSION, Invalide, audit, audit_lire, hash_admin, job_start, lire, mdp_aleatoire, port,
                   run, save_cfg, svc_etat, totp_nouveau, valider)
from .formulaires import editer_liste, formulaire, ip_libre, lire_formulaire, tableau
from .ui import bouton_action, cache, case, champ, e, fichier, form, jauge, liste, page, pastille

PAGES, ACTIONS = {}, {}


def route(chemin, action=False):
    def deco(fn):
        (ACTIONS if action else PAGES)[chemin] = fn
        return fn
    return deco


def P_(q, titre, corps, actif=None):
    inactifs = [m['cle'] for m in M.CATALOGUE if not q.cfg['modules'][m['cle']].get('actif')]
    return page(titre, corps, actif or q.chemin, q.sess, q.flash, en_attente=q.cfg['etat'].get('modifie'),
                retour=apply.retour_en_attente(), inactifs=inactifs)


def carte(titre, corps, cls=''):
    return '<div class="card %s"><h2>%s</h2>%s</div>' % (cls, e(titre), corps)


def stat(lib, val, extra=''):
    return '<div class="stat"><small>%s</small><b>%s</b>%s</div>' % (e(lib), val, extra)


def suivi_job(nom, titre='Déroulement'):
    j = JOBS.get(nom)
    if not j:
        return ''
    return carte(titre, '<p>État : <b id="jobstate">%s</b></p><pre id="joblog" data-job="%s">%s</pre>' % (e(j['etat']), e(nom), e(j['log'])))


def modifie(q):
    q.cfg['etat']['modifie'] = True
    save_cfg(q.cfg)


def etat_svc(s):
    st = svc_etat(s)
    return '%s%s' % (pastille('ok' if st == 'active' else ('warn' if st in ('activating', 'reloading') else 'ko')), e(st))


# ================================================================== tableau de bord
@route('/')
def p_accueil(q):
    cfg = q.cfg
    r = systeme.ressources()
    osr = systeme.os_release()
    actifs = [m for m in M.CATALOGUE if cfg['modules'][m['cle']].get('actif')]
    svcs = ['mcie-server-admin', 'ssh']
    for m in actifs:
        svcs += M.services(m, cfg['modules'][m['cle']]['reglages'])
    svcs = list(dict.fromkeys(svcs))
    h = carte('Services', '<div class="grid">%s</div>' % ''.join(
        '<div class="stat"><small>%s</small><b>%s</b></div>' % (e(s), etat_svc(s)) for s in svcs))
    disques = ''.join(stat('Disque %s · %d %%' % (d['point'], d['pct']), '%.0f Go libres' % d['libre_go'], jauge(d['pct'])) for d in r['disques'][:4])
    h += carte('Ressources', '<div class="grid">%s%s%s%s%s</div>' % (
        stat('Charge (1 / 5 / 15 min)', '%.2f · %.2f · %.2f' % r['charge']), stat('Mémoire · %d %%' % r['mem_pct'], '%d Mo' % r['mem_total'], jauge(r['mem_pct'])),
        disques, stat('En service depuis', e(r['uptime'])), stat('Température', '%s °C' % r['temp'] if r['temp'] is not None else '—')))
    roles = systeme.roles(cfg)
    lignes = ''.join('<tr><td><b>%s</b></td><td><span class="badge">%s</span></td><td>%s</td><td>%s</td><td><code>%s</code></td></tr>' % (
        e(i['nom']), e(roles.get(i['nom'], '—')), pastille('ok' if i['etat'] == 'up' else 'ko') + e(i['etat']), e(', '.join(i['adresses']) or '—'), e(i['mac']))
        for i in systeme.interfaces_detectees())
    gw, dev = systeme.passerelle_actuelle()
    h += carte('Réseau', '<table><tr><th>Interface</th><th>Zone</th><th>État</th><th>Adresses</th><th>MAC</th></tr>%s</table>'
               '<p class="help">Passerelle : %s · DNS amont : %s · <a href="/reseau">régler le réseau</a></p>' % (
                   lignes, e(gw or '—'), e(cfg['serveur'].get('dns_amont'))))
    h += carte('Modules actifs (%d / %d)' % (len(actifs), len(M.CATALOGUE)), '<div class="grid">%s</div><p class="help"><a href="/centre">Centre logiciel</a> : installer, activer ou retirer des modules.</p>' % ''.join(
        '<div class="stat"><small>%s</small><b><a href="/m/%s">%s</a></b></div>' % (e(m['groupe']), m['cle'], e(m['titre'])) for m in actifs))
    nko = sum(1 for x in checks.diagnostic(cfg) if x[1] == 'ko') if q.query.get('diag') else None
    h += carte('Système', '<div class="grid">%s%s%s%s</div>%s' % (
        stat('Système', e(osr.get('PRETTY_NAME', 'Debian'))), stat('Serveur', e(gen.fqdn(cfg))),
        stat('MCIE Server', e(VERSION)), stat('Configuration appliquée', e(cfg['etat'].get('applique_le') or 'jamais')),
        '<p class="help">%s</p>' % ('Diagnostic : %d problème(s) — <a href="/diagnostic">voir</a>' % nko if nko is not None else
                                     '<a href="/?diag=1">Compter les problèmes</a> · <a href="/diagnostic">Diagnostic complet</a>')))
    return P_(q, 'Tableau de bord', h)


# ================================================================== assistant
PROFILS = {
    'fichiers': ('Serveur de fichiers', ['annuaire', 'partages', 'ntp', 'sauvegarde', 'fail2ban', 'antivirus', 'supervision', 'majauto']),
    'passerelle': ('Passerelle et pare-feu', ['parefeu', 'dhcpdns', 'vpn', 'proxy', 'bouclier', 'fail2ban', 'ntp', 'supervision', 'majauto']),
    'ad': ('Contrôleur de domaine', ['annuaire', 'partages', 'ntp', 'dhcpdns', 'sauvegarde', 'fail2ban', 'majauto']),
    'web': ('Serveur web', ['web', 'php', 'bdd', 'ftp', 'sauvegarde', 'fail2ban', 'bouclier', 'majauto']),
    'webcomplet': ('Serveurs web complets (Apache, Nginx, Tomcat, PHP, MariaDB 11.8 et 10.11, phpMyAdmin)',
                   ['web', 'php', 'nginx', 'tomcat', 'bdd', 'conteneurs', 'mariadb10', 'phpmyadmin', 'ftp', 'sauvegarde', 'fail2ban', 'bouclier', 'majauto']),
    'complet': ('Tout-en-un (PME / école)', ['annuaire', 'partages', 'parefeu', 'dhcpdns', 'vpn', 'web', 'bdd', 'ntp', 'sauvegarde', 'fail2ban',
                                            'bouclier', 'antivirus', 'supervision', 'majauto', 'impression']),
    'mcie': ('Applications MCIE (ITSM, Supervision, Kanban, Visio, Cloud)', list(M.MCIE_PAR_CLE) + ['sauvegarde', 'fail2ban', 'majauto']),
    'applis': ('Applications d\'autres éditeurs (GLPI, OCS, Zabbix, Kanboard, Nextcloud)', ['web', 'conteneurs', 'glpi', 'ocs', 'zabbix', 'kanboard', 'nextcloud',
                                                                                  'sauvegarde', 'fail2ban', 'majauto']),
}


@route('/assistant')
def p_assistant(q):
    cfg = q.cfg
    ci = certificats.infos()
    etapes = [
        (bool(cfg['serveur'].get('hostname') and cfg['serveur'].get('domaine')), 'Nom et domaine du serveur', '/serveur',
         'Nom complet (ex. serveur.inframcie.fr), domaine, DNS amont (ex. NAS 192.168.0.2), fuseau, e-mail des alertes.'),
        (bool(cfg['reseau'].get('interfaces')), 'Zones du réseau', '/reseau', 'Dites quelle carte est le réseau local (vert) et, pour une passerelle, Internet (rouge).'),
        (bool(ci and not ci['autosigne']), 'Certificat', '/certificats', 'Let\'s Encrypt pour un certificat reconnu par tous les navigateurs.'),
        (not any(a.get('defaut') for a in cfg['admins']) and any(a.get('totp') for a in cfg['admins']), 'Sécurité de l\'administration', '/securite',
         'Mot de passe personnel et double authentification (application TOTP).'),
        (any(cfg['modules'][k].get('installe') for k in ('partages', 'web', 'dhcpdns', 'vpn')), 'Modules', '/centre', 'Choisissez un profil ci-dessous ou des modules à la carte.'),
        (cfg['modules']['sauvegarde'].get('actif'), 'Sauvegarde', '/m/sauvegarde', 'Disque USB ou NAS : une sauvegarde chiffrée chaque nuit.'),
        (bool(cfg['etat'].get('applique_le')), 'Appliquer', '/appliquer', 'Écrit la configuration, vérifie et redémarre les services.'),
    ]
    li = ''.join('<li><span class="dot %s"></span><div><b><a href="%s">%d. %s</a></b><br><span class="help">%s</span></div></li>' % (
        'ok' if ok else 'warn', u, i + 1, e(t), e(d)) for i, (ok, t, u, d) in enumerate(etapes))
    prof = ''.join('<div class="mod"><h3>%s</h3><p>%s</p><div class="pied-mod">%s</div></div>' % (
        e(t), e(', '.join(M.PAR_CLE[k]['titre'] for k in mods)),
        bouton_action('/assistant', q.sess, 'Installer ce profil', 'Installer les modules du profil « %s » ?' % t, 'mini', do='profil', profil=k))
        for k, (t, mods) in PROFILS.items())
    return P_(q, 'Assistant de démarrage', carte('Étapes', '<ul class="steps">%s</ul>' % li) +
              carte('Profils prêts à l\'emploi', '<div class="mods">%s</div>' % prof) + suivi_job('modules', 'Installation des modules'))


@route('/assistant', action=True)
def a_assistant(q):
    k = q.f.get('profil')
    if k not in PROFILS:
        return [(False, 'Profil inconnu.')]
    if k == 'ad':
        q.cfg['modules']['annuaire']['reglages']['mode'] = 'ad'
    return installer_modules(q, PROFILS[k][1])


def installer_modules(q, cles):
    cfg = q.cfg
    cles = M.avec_dependances(cles)
    a_installer = [c for c in cles if not cfg['modules'][c].get('installe')]
    for c in cles:
        cfg['modules'][c]['actif'] = True
    save_cfg(cfg)
    paq = sorted(set(p for c in a_installer for p in M.paquets(M.PAR_CLE[c], cfg['modules'][c]['reglages'])))
    from .core import APT_ENV, load_cfg

    def finir():
        c2 = load_cfg()
        for c in cles:
            c2['modules'][c]['installe'] = True
            c2['modules'][c]['actif'] = True
        save_cfg(c2)
        if not os.path.exists(P(certificats.CRT)):
            certificats.autosigne(c2)
        return '\n'.join(('✓ ' if ok else '✗ ') + t for ok, t in apply.appliquer(c2))
    from . import serveurs
    et = serveurs.avant_apt(cfg, a_installer) + ([('apt-get update', ['apt-get', 'update', '-q'], APT_ENV),
           ('apt-get install (%d paquets)' % len(paq), ['apt-get', 'install', '-y', '-q', '--no-install-recommends'] + paq, APT_ENV)] if paq else [])
    et += serveurs.apres_apt(cfg, a_installer)
    et.append(('activation et application', finir, None))
    if not job_start('modules', et):
        return [(False, 'Une installation est déjà en cours.')]
    audit(q.user, 'installation de modules', ', '.join(cles))
    return [(True, 'Installation lancée : %s. Suivez le déroulement ci-dessous.' % ', '.join(M.PAR_CLE[c]['titre'] for c in cles))]


# ================================================================== diagnostic
@route('/diagnostic')
def p_diagnostic(q):
    d = checks.diagnostic(q.cfg)
    lignes, rub = '', None
    for r, st, t, det, cons in d:
        if r != rub:
            lignes += '<tr><th colspan="3">%s</th></tr>' % e(r)
            rub = r
        lignes += '<tr><td>%s%s</td><td>%s</td><td class="help">%s</td></tr>' % (pastille(st), e(t), e(det), e(cons) if st != 'ok' else '')
    n = sum(1 for x in d if x[1] == 'ko')
    h = carte('%d vérifications · %d problème(s) · %d avertissement(s)' % (len(d), n, sum(1 for x in d if x[1] == 'warn')),
              '<table>%s</table>%s' % (lignes, form('/diagnostic', q.sess, '', 'Réparer automatiquement', 'Lancer la réparation générale ?')))
    return P_(q, 'Diagnostic', h + suivi_job('reparer', 'Réparation'))


@route('/diagnostic', action=True)
def a_diagnostic(q):
    ok = job_start('reparer', [('réparation générale', lambda: '\n'.join(checks.reparer()), None)])
    audit(q.user, 'réparation')
    return [(ok, 'Réparation lancée.' if ok else 'Réparation déjà en cours.')]


# ================================================================== centre logiciel
@route('/centre')
def p_centre(q):
    cfg = q.cfg
    h = ''
    for g in M.GROUPES:
        cartes = ''
        for m in [x for x in M.CATALOGUE if x['groupe'] == g]:
            d = cfg['modules'][m['cle']]
            if d.get('actif') and d.get('installe'):
                etat, bt = '<span class="ok">actif</span>', bouton_action('/centre', q.sess, 'Désactiver', 'Désactiver « %s » ? (les services sont arrêtés, rien n\'est effacé)' % m['titre'], do='desactiver', cle=m['cle'])
            elif d.get('installe'):
                etat, bt = '<span class="warn">installé, inactif</span>', bouton_action('/centre', q.sess, 'Activer', do='activer', cle=m['cle']) + ' ' + bouton_action(
                    '/centre', q.sess, 'Retirer', 'Désinstaller les paquets de « %s » ? Les données restent sur le disque.' % m['titre'], do='retirer', cle=m['cle'])
            else:
                etat, bt = '<span class="help">non installé</span>', bouton_action('/centre', q.sess, 'Installer', 'Installer « %s » (%s) ?' % (
                    m['titre'], ', '.join(M.paquets(m, d['reglages'])) or 'aucun paquet'), 'mini', do='installer', cle=m['cle'])
            cartes += '<div class="mod%s"><h3><a href="/m/%s">%s</a></h3><p>%s</p><span class="ns">NethServer 7 : %s</span><div class="pied-mod">%s<span>%s</span></div></div>' % (
                ' on' if d.get('actif') and d.get('installe') else '', m['cle'], e(m['titre']), e(m['resume']), e(m['ns7']), etat, bt)
        h += carte(g, '<div class="mods">%s</div>' % cartes)
    return P_(q, 'Centre logiciel', suivi_job('modules', 'Installation des modules') + h)


@route('/centre', action=True)
def a_centre(q):
    cle, do = q.f.get('cle'), q.f.get('do')
    if cle not in M.PAR_CLE:
        return [(False, 'Module inconnu.')]
    m = M.PAR_CLE[cle]
    d = q.cfg['modules'][cle]
    if do == 'installer':
        return installer_modules(q, [cle])
    if do in ('activer', 'desactiver'):
        d['actif'] = do == 'activer'
        modifie(q)
        audit(q.user, do, cle)
        return [(True, '« %s » %s : cliquez sur « Appliquer maintenant ».' % (m['titre'], 'activé' if d['actif'] else 'désactivé'))]
    if do == 'retirer':
        ok = job_start('modules', apply.etapes_retrait(cle, q.cfg, purger=True))
        audit(q.user, 'retrait', cle)
        return [(ok, 'Retrait lancé.' if ok else 'Une opération est déjà en cours.')]
    return [(False, 'Action inconnue.')]


# ================================================================== pages génériques des modules
EXTRAS, ACTIONS_MOD = {}, {}


def extra(cle):
    def deco(fn):
        EXTRAS[cle] = fn
        return fn
    return deco


def action_mod(cle):
    def deco(fn):
        ACTIONS_MOD[cle] = fn
        return fn
    return deco


def p_module(q, cle):
    m = M.PAR_CLE.get(cle)
    if not m:
        return None
    d = q.cfg['modules'][cle]
    act = '/m/' + cle
    entete = '<p>%s</p><p class="help">Équivalent NethServer 7 : %s · paquets Debian : <code>%s</code></p>' % (
        e(m['resume']), e(m['ns7']), e(' '.join(M.paquets(m, d['reglages'])) or '—'))
    if not d.get('installe'):
        entete += '<p class="warn">Module non installé.</p>' + form('/centre', q.sess, cache(do='installer', cle=cle), 'Installer « %s »' % m['titre'])
    elif not d.get('actif'):
        entete += '<p class="warn">Module installé mais inactif.</p>' + form('/centre', q.sess, cache(do='activer', cle=cle), 'Activer')
    else:
        svcs = M.services(m, d['reglages'])
        if svcs:
            entete += '<p>%s</p>' % ' · '.join('%s %s' % (e(s), etat_svc(s)) for s in svcs)
    h = carte(m['titre'], entete)
    if cle in EXTRAS and d.get('installe'):
        try:
            h += EXTRAS[cle](q, m, d)
        except Exception as ex:  # noqa
            h += carte('Informations', '<p class="ko">%s</p>' % e(ex))
    if m['reglages']:
        h += carte('Réglages', form(act, q.sess, cache(do='reglages') + formulaire(m['reglages'], d['reglages'])))
    for nom, spec in m['listes'].items():
        cols = []
        if cle == 'vpn' and nom == 'pairs':
            cols = [('Configuration', lambda el: '' if el.get('cle_publique') else '<a href="/telecharger/wg/%s">.conf</a> · <a href="/m/vpn?qr=%s">QR code</a>' % (e(el['nom']), e(el['nom'])))]
        if cle == 'vpn' and nom == 'clients_ovpn':
            cols = [('Fichier', lambda el: '<a href="/telecharger/ovpn/%s">%s.ovpn</a>' % (e(el['nom']), e(el['nom'])))]
        if cle in ('bdd', 'mariadb10'):
            cols = [('Mot de passe', lambda el: '<code>%s</code>' % e(el.get('mdp', '')))]
        h += carte(spec['titre'], tableau(spec, d['listes'].get(nom, []), q.sess, act, nom, cols))
    return P_(q, m['titre'], h, act)


def completer_element(cfg, cle, nom):
    if cle == 'vpn' and nom == 'pairs':
        def c(el, lst, ancien):
            if not el.get('ip'):
                el['ip'] = ancien['ip'] if ancien and ancien.get('ip') else ip_libre(cfg['modules']['vpn']['reglages']['wg_reseau'], [x.get('ip') for x in lst])
        return c
    if cle == 'web' and nom == 'sites':
        def c(el, lst, ancien):
            el['dossier'] = el.get('dossier') or '/var/www/vhosts/%s' % el['nom']
        return c
    if cle == 'partages':
        def c(el, lst, ancien):
            el['chemin'] = el.get('chemin') or '/srv/partages/%s' % el['nom']
        return c
    return None


def a_module(q, cle):
    m = M.PAR_CLE.get(cle)
    if not m:
        return [(False, 'Module inconnu.')]
    d = q.cfg['modules'][cle]
    do = q.f.get('do', '')
    if do == 'reglages':
        d['reglages'].update(lire_formulaire(m['reglages'], q.f, '', d['reglages']))
        if cle == 'annuaire' and d['reglages'].get('netbios'):
            d['reglages']['netbios'] = d['reglages']['netbios'].upper()[:15]
        modifie(q)
        audit(q.user, 'réglages', cle)
        return [(True, 'Réglages enregistrés : cliquez sur « Appliquer maintenant ».')]
    if do in ('ajouter', 'modifier', 'supprimer'):
        nom = q.f.get('liste')
        if nom not in m['listes']:
            return [(False, 'Liste inconnue.')]
        msg = editer_liste(d, m['listes'][nom], nom, q.f, completer_element(q.cfg, cle, nom))
        if cle == 'vpn' and do == 'supprimer' and nom == 'clients_ovpn':
            revoquer_ovpn(q.f.get('ident', ''))
        modifie(q)
        audit(q.user, '%s %s' % (do, nom), '%s : %s' % (cle, q.f.get('ident') or q.f.get('x_' + m['listes'][nom]['id'], '')))
        return [(True, msg + ' Cliquez sur « Appliquer maintenant ».')]
    if cle in ACTIONS_MOD:
        return ACTIONS_MOD[cle](q, m, d, do)
    return [(False, 'Action inconnue.')]


def revoquer_ovpn(nom):
    if not re.match(r'^[A-Za-z0-9._-]+$', nom):
        return
    env = {'EASYRSA_PKI': '/etc/openvpn/mcie-pki', 'EASYRSA_BATCH': '1'}
    run(['/usr/share/easy-rsa/easyrsa', 'revoke', nom], env=env, timeout=60)
    run(['/usr/share/easy-rsa/easyrsa', 'gen-crl'], env=env, timeout=60)


# ------------------------------------------------------------------ compléments par module
@extra('vpn')
def x_vpn(q, m, d):
    h = ''
    if d['reglages'].get('wireguard'):
        try:
            _, pub = gen.cle_wg('serveur')
        except Exception as ex:  # noqa
            pub = '(%s)' % ex
        rc, out = run(['wg', 'show', 'wg0'], ro=True, timeout=10)
        h += '<p>Clé publique du serveur : <code>%s</code> · point d\'accès <code>%s:%s</code></p><pre>%s</pre>' % (
            e(pub), e(gen.point_acces(q.cfg)), e(d['reglages'].get('wg_port')), e(out if rc == 0 else 'tunnel wg0 arrêté'))
    nom = q.query.get('qr')
    if nom:
        p = next((x for x in d['listes'].get('pairs', []) if x['nom'] == nom), None)
        if p:
            conf = gen.wg_client(q.cfg, p)
            rc, svg = run(['qrencode', '-t', 'SVG', '-o', '-'], inp=conf, ro=True, timeout=10)
            h += '<h3>%s</h3><div class="qr">%s</div><p class="help">Application WireGuard › « + » › « Scanner un QR code ».</p>' % (
                e(nom), svg if rc == 0 and svg.lstrip().startswith('<') else '<p class="warn">qrencode absent : téléchargez le fichier .conf.</p>')
    return carte('État du VPN', h) if h else ''


@extra('sauvegarde')
def x_sauvegarde(q, m, d):
    et = lire('/var/lib/mcie-server/sauvegarde.etat').strip() or 'aucune sauvegarde pour l\'instant'
    lst = ''
    if q.query.get('liste'):
        rc, out = run(['/usr/local/sbin/mcie-sauvegarde', '--json'], ro=True, timeout=120)
        try:
            snaps = json.loads(out)
            lst = '<table><tr><th>Identifiant</th><th>Date</th><th>Machine</th><th></th></tr>%s</table>' % ''.join(
                '<tr><td><code>%s</code></td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                    e(s['short_id']), e(s['time'][:19].replace('T', ' ')), e(s.get('hostname')),
                    bouton_action('/m/sauvegarde', q.sess, 'Restaurer…', 'Restaurer cette sauvegarde dans /var/restauration/%s (rien n\'est écrasé) ?' % s['short_id'],
                                  do='restaurer', ident=s['short_id'])) for s in reversed(snaps))
        except (ValueError, KeyError, TypeError):
            lst = '<pre>%s</pre>' % e(out[-2000:])
    h = '<p>Dernier résultat : <b>%s</b></p>%s %s <a class="btn sec" href="/m/sauvegarde?liste=1">Lister les sauvegardes</a>%s' % (
        e(et), form('/m/sauvegarde', q.sess, cache(do='lancer'), 'Sauvegarder maintenant', inline=True),
        form('/m/sauvegarde', q.sess, cache(do='verifier'), 'Vérifier le dépôt', cls='sec', inline=True), lst)
    h += '<p class="help">Mot de passe du dépôt : <code>/etc/mcie-server/restic.mdp</code> — <b>gardez-en une copie hors du serveur</b>, sans lui la sauvegarde est illisible.</p>'
    return carte('Sauvegardes', h) + suivi_job('sauvegarde', 'Sauvegarde en cours')


@action_mod('sauvegarde')
def y_sauvegarde(q, m, d, do):
    if do == 'lancer':
        ok = job_start('sauvegarde', [('mcie-sauvegarde', ['/usr/local/sbin/mcie-sauvegarde'], None),
                                      ('journal', ['tail', '-n', '40', '/var/log/mcie-sauvegarde.log'], None)])
    elif do == 'verifier':
        ok = job_start('sauvegarde', [('restic check', ['/usr/local/sbin/mcie-sauvegarde', '--verifier'], None)])
    elif do == 'restaurer' and re.match(r'^[0-9a-f]{8}$', q.f.get('ident', '')):
        ok = job_start('sauvegarde', [('restauration', ['/usr/local/sbin/mcie-sauvegarde', '--restaurer', q.f['ident']], None)])
    else:
        return [(False, 'Action inconnue.')]
    audit(q.user, 'sauvegarde : ' + do, q.f.get('ident', ''))
    return [(ok, 'Lancé.' if ok else 'Une opération de sauvegarde est déjà en cours.')]


@extra('fail2ban')
def x_fail2ban(q, m, d):
    rc, out = run(['fail2ban-client', 'banned'], ro=True, timeout=15)
    lignes = ''
    try:
        import ast
        for prison in ast.literal_eval(out or '[]'):
            for p, ips in prison.items():
                for ip in ips:
                    lignes += '<tr><td>%s</td><td><code>%s</code></td><td>%s</td></tr>' % (e(p), e(ip), bouton_action(
                        '/m/fail2ban', q.sess, 'Débannir', do='debannir', ip=ip, prison=p))
    except (ValueError, SyntaxError, AttributeError):
        pass
    return carte('Adresses bannies', '<table><tr><th>Prison</th><th>Adresse</th><th></th></tr>%s</table>' % lignes if lignes else '<p class="help">Aucune adresse bannie.</p>')


@action_mod('fail2ban')
def y_fail2ban(q, m, d, do):
    ip = valider('ip', q.f.get('ip'), 'Adresse')
    prison = q.f.get('prison', '')
    if do != 'debannir' or not re.match(r'^[a-z0-9-]+$', prison):
        return [(False, 'Action inconnue.')]
    rc, out = run(['fail2ban-client', 'set', prison, 'unbanip', ip], timeout=20)
    audit(q.user, 'débannir', ip)
    return [(rc == 0, '%s débannie.' % ip if rc == 0 else out[-200:])]


@extra('ips')
def x_ips(q, m, d):
    rc, out = run(['tail', '-n', '4000', '/var/log/suricata/eve.json'], ro=True, timeout=10)
    al = []
    for l in out.splitlines():
        if '"event_type":"alert"' in l:
            try:
                j = json.loads(l)
                al.append(j)
            except ValueError:
                pass
    lignes = ''.join('<tr><td>%s</td><td>%s</td><td><code>%s → %s</code></td><td>%s</td></tr>' % (
        e(a.get('timestamp', '')[:19].replace('T', ' ')), e(a['alert'].get('severity')), e(a.get('src_ip')), e(a.get('dest_ip')), e(a['alert'].get('signature')))
        for a in reversed(al[-60:]))
    return carte('Dernières alertes', '<table><tr><th>Date</th><th>Gravité</th><th>Trafic</th><th>Signature</th></tr>%s</table>' % lignes if lignes else '<p class="help">Aucune alerte récente.</p>')


@extra('bouclier')
def x_bouclier(q, m, d):
    et = lire('/var/lib/mcie-server/bouclier.etat').split('\n')
    return carte('État', '<p>Dernière mise à jour : <b>%s</b> · adresses ou réseaux bloqués : <b>%s</b></p>%s' % (
        e(et[0] if et and et[0] else 'jamais'), e(et[1] if len(et) > 1 else '0'), form('/m/bouclier', q.sess, cache(do='maj'), 'Mettre à jour maintenant')))


@action_mod('bouclier')
def y_bouclier(q, m, d, do):
    ok = job_start('bouclier', [('mcie-bouclier', ['/usr/local/sbin/mcie-bouclier'], None)])
    return [(ok, 'Mise à jour lancée (quelques secondes).')]


@extra('dhcpdns')
def x_dhcp(q, m, d):
    baux = lire('/var/lib/misc/dnsmasq.leases').splitlines()
    lignes = ''.join('<tr><td>%s</td><td><code>%s</code></td><td>%s</td><td>%s</td></tr>' % (
        e(time.strftime('%Y-%m-%d %H:%M', time.localtime(int(c[0])))), e(c[1]), e(c[2]), e(c[3])) for c in (l.split() for l in baux) if len(c) >= 4)
    return carte('Baux DHCP en cours', '<table><tr><th>Fin du bail</th><th>MAC</th><th>Adresse</th><th>Nom</th></tr>%s</table>' % lignes if lignes else '<p class="help">Aucun bail.</p>')


@extra('parefeu')
def x_parefeu(q, m, d):
    rc, out = run(['journalctl', '-k', '-n', '30', '--no-pager', '-o', 'short-iso', '-g', 'MCIE-REFUS'], ro=True, timeout=15)
    z = gen.zones(q.cfg)
    zh = ' · '.join('<b>%s</b> : %s' % (k, e(', '.join(v) or '—')) for k, v in z.items())
    return carte('Zones et refus récents', '<p>%s · <a href="/reseau">changer les zones</a></p><pre>%s</pre><p class="help">Règles complètes : <code>sudo nft list ruleset</code></p>' % (
        zh, e(out or 'aucun refus journalisé')))


@extra('web')
def x_web(q, m, d):
    noms = [s['nom'] for s in d['listes'].get('sites', [])] + [p['nom'] for p in d['listes'].get('proxys', [])]
    le = certificats.lister_letsencrypt()
    lignes = ''.join('<tr><td>%s</td><td>%s</td></tr>' % (e(n), '<span class="ok">Let\'s Encrypt</span>' if n in le else '<span class="warn">certificat du serveur</span>') for n in noms)
    return carte('Certificats des sites', ('<table>%s</table>' % lignes if lignes else '<p class="help">Aucun site.</p>') +
                 '<p class="help">Demandez les certificats Let\'s Encrypt dans <a href="/certificats">Certificats</a> (les noms doivent pointer vers ce serveur, port 80 ouvert).</p>')


@extra('supervision')
def x_supervision(q, m, d):
    rc, out = run(['vnstat', '--json', 'd', '7'], ro=True, timeout=15)
    lignes = ''
    try:
        for i in json.loads(out)['interfaces']:
            for j in i['traffic'].get('day', [])[-7:]:
                lignes += '<tr><td>%s</td><td>%04d-%02d-%02d</td><td>%.1f Mo</td><td>%.1f Mo</td></tr>' % (
                    e(i['name']), j['date']['year'], j['date']['month'], j['date']['day'], j['rx'] / 1e6, j['tx'] / 1e6)
    except (ValueError, KeyError, TypeError):
        pass
    rc, sens = run(['sensors'], ro=True, timeout=10)
    return carte('Bande passante (7 jours) et capteurs', ('<table><tr><th>Interface</th><th>Jour</th><th>Reçu</th><th>Envoyé</th></tr>%s</table>' % lignes if lignes else
                                                           '<p class="help">vnStat collecte encore les données.</p>') + '<pre>%s</pre>' % e(sens if rc == 0 else 'capteurs indisponibles'))


@extra('onduleur')
def x_onduleur(q, m, d):
    nom = d['reglages'].get('serveur') if d['reglages'].get('mode') == 'netclient' else '%s@localhost' % (d['reglages'].get('nom') or 'ups')
    rc, out = run(['upsc', nom], ro=True, timeout=10)
    return carte('État de l\'onduleur', '<pre>%s</pre>' % e(out if rc == 0 else 'onduleur injoignable : ' + out))


@extra('conteneurs')
def x_conteneurs(q, m, d):
    rc, out = run(['podman', 'ps', '-a', '--format', 'json'], ro=True, timeout=20)
    lignes = ''
    try:
        for c in json.loads(out or '[]'):
            n = (c.get('Names') or ['?'])[0]
            lignes += '<tr><td>%s</td><td><code>%s</code></td><td>%s</td><td>%s %s</td></tr>' % (
                e(n), e(c.get('Image')), e(c.get('State')), bouton_action('/m/conteneurs', q.sess, 'Démarrer', do='start', nom=n),
                bouton_action('/m/conteneurs', q.sess, 'Arrêter', do='stop', nom=n))
    except (ValueError, TypeError):
        pass
    return carte('Conteneurs', ('<table><tr><th>Nom</th><th>Image</th><th>État</th><th></th></tr>%s</table>' % lignes if lignes else '<p class="help">Aucun conteneur.</p>') +
                 '<p class="help">Créer : <code>sudo podman run -d --name nom -p 8080:80 docker.io/library/nginx</code>, puis ouvrez le port dans le pare-feu.</p>')


@action_mod('conteneurs')
def y_conteneurs(q, m, d, do):
    n = q.f.get('nom', '')
    if do not in ('start', 'stop') or not re.match(r'^[A-Za-z0-9_.-]+$', n):
        return [(False, 'Action inconnue.')]
    rc, out = run(['podman', do, n], timeout=60)
    return [(rc == 0, out[-200:])]


@extra('messagerie')
def x_messagerie(q, m, d):
    ici = os.path.exists(P('/opt/mc-email-admin')) or os.path.exists(P('/opt/mcie-mail-server'))
    url = d['reglages'].get('adresse') or ('https://%s:10999' % gen.fqdn(q.cfg) if ici else '')
    h = '<p>MCIE Mail %s.</p>' % ('est installé sur ce serveur' if ici else 'n\'est pas installé sur ce serveur')
    if url:
        h += '<p><a class="btn" href="%s" target="_blank" rel="noopener">Ouvrir MCIE Mail Server Administration</a></p>' % e(url)
    h += ('<p class="help">Installer MCIE Mail : <a href="https://github.com/mcie-project/mcie-mail" target="_blank" rel="noopener">github.com/mcie-project/mcie-mail</a> '
          '(ISO dédiée ou <code>sudo sh install.sh</code>). Sur le même serveur, MCIE Mail utilise les ports 10999, 10443, 10445… et MCIE Server le port 10990 : '
          'ils cohabitent.</p>')
    return carte('MCIE Mail', h)


# ------------------------------------------------------------------ applications en conteneurs
def x_appli(q, m, d):
    from . import applis
    url, u, mdp, aide, env = applis.identifiants(q.cfg, m['cle'])
    h = '<p><a class="btn" href="%s" target="_blank" rel="noopener">Ouvrir %s</a> <code>%s</code></p>' % (e(url), e(applis.APPLIS[m['cle']]['titre']), e(url))
    h += '<table><tr><th>Compte initial</th><td><code>%s</code></td></tr><tr><th>Mot de passe initial</th><td><code>%s</code></td></tr>' % (e(u), e(mdp or ''))
    if env.get('MARIADB_PASSWORD'):
        h += '<tr><th>Base MariaDB (conteneur)</th><td>base <code>%s</code>, utilisateur <code>%s</code>, mot de passe <code>%s</code></td></tr>' % (
            e(m['cle']), e(m['cle']), e(env['MARIADB_PASSWORD']))
    h += '</table><p class="help">%s</p>' % e(aide)
    if m['cle'] == 'nextcloud' and d['reglages'].get('office'):
        h += '<p class="help">Nextcloud Office : https://%s — l\'application « Nextcloud Office » est réglée automatiquement.</p>' % e(applis.nom_office(q.cfg))
    h += ('<p class="help">Le nom DNS doit pointer vers ce serveur (module DHCP et DNS : ajoutez l\'enregistrement, ou chez votre hébergeur DNS). '
          'Certificat : « Certificats » → Let\'s Encrypt pour ce nom. Mise à jour automatique chaque nuit vers la dernière version publiée.</p>')
    rc, out = run(['podman', 'ps', '-a', '--filter', 'name=mcie-%s' % m['cle'], '--format', '{{.Names}}  {{.Status}}  {{.Image}}'], ro=True, timeout=20)
    h += '<pre>%s</pre>' % e(out.strip() or 'conteneurs pas encore créés : cliquez sur « Appliquer maintenant »')
    h += form('/m/' + m['cle'], q.sess, cache(do='maj'), 'Mettre à jour maintenant (dernière version)')
    return carte('Application', h)


def y_appli(q, m, d, do):
    if do != 'maj':
        return [(False, 'Action inconnue.')]
    nom = 'maj-' + m['cle']
    job_start(nom, [('téléchargement de la dernière version et redémarrage', ['/usr/local/sbin/mcie-applis', 'maj', m['cle']], None)])
    audit(q.user, 'mise à jour application', m['cle'])
    return [(True, 'Mise à jour de %s lancée (quelques minutes).' % m['titre'])]


for _c in ('glpi', 'ocs', 'zabbix', 'kanboard', 'nextcloud'):
    EXTRAS[_c] = x_appli
    ACTIONS_MOD[_c] = y_appli


# ------------------------------------------------------------------ serveurs web, PHP, Tomcat, MariaDB 10.11, phpMyAdmin (2.0)
@extra('php')
def x_php(q, m, d):
    from . import serveurs
    r = d['reglages']
    lignes = ''
    for v in M.VERSIONS_PHP:
        coche = r.get('v' + v.replace('.', ''))
        inst = os.path.exists(P('/usr/sbin/php-fpm%s' % v))
        etat = (etat_svc('php%s-fpm' % v) if inst else '<span class="warn">à installer</span>') if coche else ('<span class="help">installé, non coché</span>' if inst else '—')
        orig = 'Debian 13' if v == M.PHP_DEBIAN else 'dépôt Sury'
        fin = M.PHP_FIN[v]
        alerte = ' class="ko"' if v in ('7.4', '8.0', '8.1') and coche else ''
        lignes += '<tr><td><b>PHP %s</b>%s</td><td>%s</td><td%s>%s</td><td>%s</td><td><code>/run/php/php%s-fpm.sock</code></td></tr>' % (
            e(v), ' (par défaut)' if v == serveurs.version_defaut(q.cfg) else '', e(orig), alerte, e(fin), etat, e(v))
    h = '<table><tr><th>Version</th><th>Origine</th><th>Support</th><th>État</th><th>Socket PHP-FPM</th></tr>%s</table>' % lignes
    h += ('<p class="help">Cochez les versions dans « Réglages », enregistrez, puis cliquez sur « Installer les versions cochées ». '
          'Les versions autres que %s viennent du dépôt d\'Ondřej Surý (packages.sury.org), un dépôt tiers reconnu mais non officiel Debian ; '
          'MCIE Server l\'ajoute avec des priorités qui laissent PHP %s et les paquets « php-* » génériques à Debian. '
          'PHP 7.4, 8.0 et 8.1 ne reçoivent plus de correctifs de sécurité du projet PHP : réservez-les aux anciennes applications, '
          'sur le réseau local.</p>') % (M.PHP_DEBIAN, M.PHP_DEBIAN)
    h += ('<p class="help">Dans Apache (« Sites web ») et Nginx, chaque site choisit sa version : champ « PHP ». '
          'En ligne de commande : <code>php8.2 -v</code>, <code>php</code> = version par défaut.</p>')
    h += form('/m/php', q.sess, cache(do='installer_versions'), 'Installer les versions cochées')
    return carte('Versions de PHP', h)


@action_mod('php')
def y_php(q, m, d, do):
    if do != 'installer_versions':
        return [(False, 'Action inconnue.')]
    from . import serveurs
    from .core import APT_ENV, load_cfg
    paq = [p for p in M.paquets(m, d['reglages']) if not checks.pkg_installe(p)]
    et = serveurs.avant_apt(q.cfg, ['php'])
    if paq:
        et += [('apt-get update', ['apt-get', 'update', '-q'], APT_ENV),
               ('apt-get install (%d paquets)' % len(paq), ['apt-get', 'install', '-y', '-q', '--no-install-recommends'] + paq, APT_ENV)]
    et.append(('application', lambda: '\n'.join(('✓ ' if ok else '✗ ') + t for ok, t in apply.appliquer(load_cfg())), None))
    ok = job_start('modules', et)
    audit(q.user, 'versions de PHP', ', '.join(M.versions_php(d['reglages'])))
    return [(ok, ('Installation lancée : PHP %s. Suivez le déroulement dans le Centre logiciel.' % ', '.join(M.versions_php(d['reglages'])))
             if ok else 'Une installation est déjà en cours.')]


@extra('nginx')
def x_nginx(q, m, d):
    r = d['reglages']
    ph, ps = r.get('port_http'), r.get('port_https')
    h = '<p>Nginx écoute sur les ports <b>%s</b> (HTTP) et <b>%s</b> (HTTPS) : <a href="https://%s:%s/" target="_blank" rel="noopener">https://%s:%s/</a></p>' % (
        e(ph), e(ps), e(gen.fqdn(q.cfg)), e(ps), e(gen.fqdn(q.cfg)), e(ps))
    if q.cfg['modules']['web'].get('installe') and int(ph or 0) in (80, 443) or int(ps or 0) in (80, 443) and q.cfg['modules']['web'].get('installe'):
        h += '<p class="ko">Apache est installé : il utilise déjà les ports 80 et 443. Choisissez d\'autres ports pour Nginx (8081 et 8444 par défaut).</p>'
    h += ('<p class="help">Configuration générée : <code>/etc/nginx/conf.d/mcie.conf</code>. Vos propres fichiers peuvent aller dans '
          '<code>/etc/nginx/sites-enabled/</code> (MCIE Server n\'y touche pas). Un site est soit un dossier (pages, PHP), soit un proxy inverse '
          '(champ « proxy inverse vers »), WebSocket compris.</p>')
    rc, out = run(['nginx', '-v'], ro=True, timeout=10)
    return carte('Nginx', h + '<pre>%s</pre>' % e(out))


@extra('tomcat')
def x_tomcat(q, m, d):
    from . import serveurs
    r = d['reglages']
    v = r.get('version') or '10'
    url = 'https://%s/' % serveurs.nom_tomcat(q.cfg)
    env = serveurs.secrets_fichier('tomcat', []) if os.path.exists(P(serveurs.ENV_DIR + '/tomcat.env')) else {}
    h = '<p><a class="btn" href="%s" target="_blank" rel="noopener">Ouvrir Tomcat</a> <code>%s</code></p>' % (e(url), e(url))
    if r.get('gestionnaire'):
        h += '<table><tr><th>Gestionnaire</th><td><code>%smanager/html</code></td></tr><tr><th>Compte</th><td><code>admin</code></td></tr>' \
             '<tr><th>Mot de passe</th><td><code>%s</code></td></tr></table>' % (e(url), e(env.get('TOMCAT_ADMIN_PASSWORD', '(créé à la première application)')))
    h += ('<p class="help">Déposez un fichier <code>.war</code> dans <code>/var/lib/tomcat%s/webapps/</code> (déploiement automatique) ou par le gestionnaire. '
          'Tomcat écoute sur 127.0.0.1:%s ; Apache le publie en HTTPS sous le nom %s (pensez au DNS et au certificat). '
          'Journaux : <code>/var/log/tomcat%s/</code>.</p>') % (e(v), e(r.get('port')), e(serveurs.nom_tomcat(q.cfg)), e(v))
    return carte('Tomcat %s' % ('11' if v == '11' else '10.1'), h)


@extra('mariadb10')
def x_mariadb10(q, m, d):
    from . import serveurs
    r = d['reglages']
    env = serveurs.secrets_fichier('mariadb10', []) if os.path.exists(P(serveurs.ENV_DIR + '/mariadb10.env')) else {}
    h = ('<table><tr><th>Serveur</th><td><code>127.0.0.1</code> port <code>%s</code>%s</td></tr>'
         '<tr><th>Compte root</th><td><code>root</code> / <code>%s</code></td></tr>'
         '<tr><th>Console</th><td><code>sudo mcie-mariadb10 console</code></td></tr></table>') % (
        e(r.get('port')), ' (et depuis le réseau local)' if r.get('reseau') else '', e(env.get('MARIADB_ROOT_PASSWORD', '(créé à la première application)')))
    h += ('<p class="help">MariaDB 10.11 LTS tourne dans un conteneur (image officielle MariaDB), car Debian 13 fournit la 11.8. '
          'Données : <code>/var/lib/mcie-server/mariadb10</code> ; export chaque nuit avec les sauvegardes (<code>/var/backups/mcie-bdd</code>). '
          'Connexion d\'une application : hôte 127.0.0.1, port %s (pas « localhost », qui désigne le socket de la 11.8).</p>') % e(r.get('port'))
    rc, out = run(['podman', 'ps', '-a', '--filter', 'name=mcie-mariadb10', '--format', '{{.Names}}  {{.Status}}  {{.Image}}'], ro=True, timeout=20)
    h += '<pre>%s</pre>' % e(out.strip() or 'conteneur pas encore créé : cliquez sur « Appliquer maintenant »')
    h += form('/m/mariadb10', q.sess, cache(do='maj'), 'Mettre à jour maintenant (dernière 10.11)')
    return carte('MariaDB 10.11', h)


@action_mod('mariadb10')
def y_mariadb10(q, m, d, do):
    if do != 'maj':
        return [(False, 'Action inconnue.')]
    ok = job_start('maj-mariadb10', [('téléchargement de la dernière 10.11 et redémarrage', ['/usr/local/sbin/mcie-mariadb10', 'maj'], None)])
    audit(q.user, 'mise à jour', 'MariaDB 10.11')
    return [(ok, 'Mise à jour de MariaDB 10.11 lancée.')]


@extra('phpmyadmin')
def x_phpmyadmin(q, m, d):
    url = 'https://%s/phpmyadmin/' % gen.fqdn(q.cfg)
    h = '<p><a class="btn" href="%s" target="_blank" rel="noopener">Ouvrir phpMyAdmin</a> <code>%s</code></p>' % (e(url), e(url))
    h += ('<p class="help">Connectez-vous avec un compte MariaDB : ceux créés dans « MariaDB 11.8 et PostgreSQL » ou « MariaDB 10.11 », '
          'ou root de MariaDB 10.11. La liste « Serveur » de la page de connexion choisit entre MariaDB 11.8 et 10.11. '
          'Accès réservé aux zones réglées ci-dessous, en HTTPS seulement.</p>')
    return carte('phpMyAdmin', h)


# ------------------------------------------------------------------ applications MCIE embarquées (2.0)
def x_mcie(q, m, d):
    from . import serveurs
    url = 'https://%s:%d/' % (gen.fqdn(q.cfg), m['port_mcie'])
    login, mdp = serveurs.identifiants_mcie(q.cfg, m['cle'])
    h = '<p><a class="btn" href="%s" target="_blank" rel="noopener">Ouvrir %s</a> <code>%s</code></p>' % (e(url), e(m['titre']), e(url))
    h += ('<table><tr><th>Compte administrateur</th><td><code>%s</code></td></tr><tr><th>Mot de passe initial</th><td><code>%s</code></td></tr>'
          '<tr><th>Service</th><td>%s %s</td></tr></table>') % (e(login), e(mdp), e(m['mcie']), etat_svc(m['mcie']))
    h += ('<p class="help">Changez le mot de passe à la première connexion (menu du compte). Certificat auto-signé au départ : '
          'l\'application propose ensuite Let\'s Encrypt ou votre propre certificat. Configuration : <code>/etc/%s</code>, données : <code>/var/lib/%s</code> '
          '(sauvegardées avec MCIE Server), commandes : <code>sudo %s-diagnostic</code>, <code>%s-sauvegarde</code>, <code>%s-restaurer</code>.</p>') % (
        e(m['mcie']), e(m['mcie']), e(m['mcie']), e(m['mcie']), e(m['mcie']))
    if m['cle'] == 'mcie_visio':
        h += ('<p class="help">Relais vidéo coturn : ports 3478 (TCP et UDP) et 49160-49400 (UDP), ouverts pour la zone choisie. '
              'Pour des participants sur Internet : renseignez l\'adresse IP publique, puis redirigez ces ports sur la box.</p>')
    h += form('/m/' + m['cle'], q.sess, cache(do='maj'), 'Mettre à jour (version fournie avec MCIE Server)')
    return carte('Application MCIE', h)


def y_mcie(q, m, d, do):
    if do != 'maj':
        return [(False, 'Action inconnue.')]
    from . import serveurs
    ok = job_start('maj-' + m['cle'], [serveurs.etape_installer_mcie(m['cle'])])
    audit(q.user, 'mise à jour application', m['titre'])
    return [(ok, 'Mise à jour de %s lancée.' % m['titre'])]


for _c in M.MCIE_PAR_CLE:
    EXTRAS[_c] = x_mcie
    ACTIONS_MOD[_c] = y_mcie


@extra('antivirus')
def x_antivirus(q, m, d):
    rc, out = run(['tail', '-n', '30', '/var/log/mcie-antivirus.log'], ro=True, timeout=10)
    return carte('Dernières analyses', '<pre>%s</pre>%s' % (e(out or 'aucune analyse'), form('/m/antivirus', q.sess, cache(do='analyser'), 'Analyser maintenant')))


@action_mod('antivirus')
def y_antivirus(q, m, d, do):
    ok = job_start('antivirus', [('analyse', ['systemctl', 'start', '--no-block', 'mcie-antivirus.service'], None)])
    return [(ok, 'Analyse lancée en arrière-plan.')]


@extra('annuaire')
def x_annuaire(q, m, d):
    r = d['reglages']
    if r.get('mode') == 'ad':
        prov = os.path.exists(P('/var/lib/samba/private/sam.ldb'))
        if prov:
            rc, out = run(['samba-tool', 'domain', 'level', 'show'], ro=True, timeout=20)
            return carte('Contrôleur de domaine', '<p class="ok">Domaine %s en service.</p><pre>%s</pre>' % (e(r.get('realm')), e(out)))
        return carte('Créer le domaine Active Directory', '<p>Le serveur va devenir contrôleur du domaine <b>%s</b> (%s). Samba devient le DNS du domaine : '
                     'les postes doivent utiliser ce serveur comme DNS.</p>%s' % (e(r.get('realm') or '?'), e(r.get('netbios') or '?'), form(
                         '/m/annuaire', q.sess, cache(do='provision') + champ('mdp_ad', 'Mot de passe du compte « Administrator »', '', 'password',
                                                                                 '8 caractères, majuscules, minuscules et chiffres'),
                         'Créer le domaine', 'Provisionner le domaine Active Directory ? (opération longue, une seule fois)'))) + suivi_job('annuaire', 'Provisionnement')
    if r.get('mode') == 'distant':
        h = form('/m/annuaire', q.sess, cache(do='tester'), 'Tester la connexion à l\'annuaire', cls='sec')
        if r.get('realm'):
            h += form('/m/annuaire', q.sess, cache(do='joindre') + champ('admin_ad', 'Compte administrateur du domaine', 'Administrator') +
                      champ('mdp_ad', 'Mot de passe', '', 'password'), 'Joindre le domaine %s' % r['realm'])
        return carte('Annuaire distant', h) + suivi_job('annuaire', 'Jonction au domaine')
    return ''


@action_mod('annuaire')
def y_annuaire(q, m, d, do):
    if do == 'provision':
        ok = job_start('annuaire', comptes.etapes_provision(q.cfg, q.f.get('mdp_ad', '')))
        audit(q.user, 'provisionnement AD', d['reglages'].get('realm'))
        return [(ok, 'Provisionnement lancé : suivez le déroulement.')]
    if do == 'tester':
        return [comptes.test_ldap(q.cfg)]
    if do == 'joindre':
        ok = job_start('annuaire', comptes.etapes_jonction(q.cfg, valider('nom', q.f.get('admin_ad'), 'Compte'), q.f.get('mdp_ad', '')))
        return [(ok, 'Jonction lancée.')]
    return [(False, 'Action inconnue.')]


# ================================================================== utilisateurs et groupes
@route('/utilisateurs')
def p_utilisateurs(q):
    cfg = q.cfg
    try:
        mode = comptes.mode(cfg)
    except Invalide as ex:
        return P_(q, 'Utilisateurs et groupes', carte('Annuaire', '<p class="warn">%s</p><p><a href="/m/annuaire">Fournisseur de comptes</a></p>' % e(ex)))
    lib = {'local': 'comptes locaux (Linux + Samba)', 'ad': 'Active Directory (Samba AD DC)', 'distant': 'annuaire distant (lecture seule)'}[mode]
    try:
        us, gs = comptes.utilisateurs(cfg), comptes.groupes(cfg)
    except Invalide as ex:
        return P_(q, 'Utilisateurs et groupes', carte('Annuaire', '<p class="ko">%s</p>' % e(ex)))
    ro = comptes.lecture_seule(cfg)
    lignes = ''
    for u in us:
        act = '' if ro else (bouton_action('/utilisateurs', q.sess, 'Désactiver' if u['actif'] else 'Activer', do='basculer', nom=u['nom'], actif='0' if u['actif'] else '1') + ' ' +
                             '<details class="inl"><summary class="btn sec mini inl">Mot de passe</summary>%s</details> ' % form(
                                 '/utilisateurs', q.sess, cache(do='mdp', nom=u['nom']) + champ('mdp_' + u['nom'], 'Nouveau mot de passe', '', 'password'), 'Changer') +
                             bouton_action('/utilisateurs', q.sess, 'Supprimer', 'Supprimer le compte « %s » ? (son dossier personnel est conservé)' % u['nom'], 'danger mini', do='supprimer', nom=u['nom']))
        lignes += '<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td class="act">%s</td></tr>' % (
            e(u['nom']), e(u['complet']), e(u.get('mail')), e(', '.join(u.get('groupes', []))), '<span class="ok">actif</span>' if u['actif'] else '<span class="ko">désactivé</span>', act)
    h = carte('Comptes · %s' % lib, '<table><tr><th>Identifiant</th><th>Nom</th><th>E-mail</th><th>Groupes</th><th>État</th><th></th></tr>%s</table>' % lignes)
    if not ro:
        h += carte('Nouveau compte', form('/utilisateurs', q.sess, cache(do='creer') + '<div class="row">%s%s%s%s</div>%s' % (
            champ('nom', 'Identifiant *', '', aide='ex. serge'), champ('complet', 'Prénom et nom'), champ('mail', 'E-mail'),
            champ('mdp', 'Mot de passe *', mdp_aleatoire(14), 'text', 'proposé au hasard : notez-le ou changez-le'),
            ''.join(case('g_' + g['nom'], g['nom'], False) for g in gs)), 'Créer le compte'))
    gl = ''.join('<tr><td><b>%s</b></td><td>%s</td><td class="act">%s %s</td></tr>' % (
        e(g['nom']), e(', '.join(g['membres'])), '' if ro else form('/utilisateurs', q.sess, cache(do='membre', groupe=g['nom']) + liste(
            'nom', 'Membre', [(u['nom'], u['nom']) for u in us], '') + liste('sens', 'Action', [('ajouter', 'ajouter'), ('retirer', 'retirer')], 'ajouter'), 'OK', inline=False),
        '' if ro else bouton_action('/utilisateurs', q.sess, 'Supprimer', 'Supprimer le groupe « %s » ?' % g['nom'], 'danger mini', do='supprimer_groupe', nom=g['nom'])) for g in gs)
    h += carte('Groupes', '<table class="tbl"><tr><th>Groupe</th><th>Membres</th><th></th></tr>%s</table>%s' % (
        gl, '' if ro else form('/utilisateurs', q.sess, cache(do='creer_groupe') + champ('nom', 'Nouveau groupe', '', aide='ex. compta'), 'Créer le groupe')))
    h += '<p class="help">Fournisseur de comptes : <a href="/m/annuaire">Utilisateurs et groupes › réglages</a>.</p>'
    return P_(q, 'Utilisateurs et groupes', h)


@route('/utilisateurs', action=True)
def a_utilisateurs(q):
    f, cfg, do = q.f, q.cfg, q.f.get('do')
    if do == 'creer':
        grps = [k[2:] for k in f if k.startswith('g_')]
        comptes.creer_utilisateur(cfg, f.get('nom'), valider('texte', f.get('complet'), 'Nom'), valider('email', f.get('mail'), 'E-mail') if f.get('mail') else '',
                                  f.get('mdp', ''), grps)
        msg = 'Compte « %s » créé.' % f.get('nom')
    elif do == 'mdp':
        comptes.definir_mdp(cfg, comptes.nom_ok(f.get('nom')), f.get('mdp_' + f.get('nom', ''), ''))
        msg = 'Mot de passe changé.'
    elif do == 'basculer':
        comptes.basculer_utilisateur(cfg, f.get('nom'), f.get('actif') == '1')
        msg = 'Compte %s.' % ('activé' if f.get('actif') == '1' else 'désactivé')
    elif do == 'supprimer':
        comptes.supprimer_utilisateur(cfg, f.get('nom'))
        msg = 'Compte supprimé.'
    elif do == 'creer_groupe':
        comptes.creer_groupe(cfg, f.get('nom'))
        msg = 'Groupe créé.'
    elif do == 'supprimer_groupe':
        comptes.supprimer_groupe(cfg, f.get('nom'))
        msg = 'Groupe supprimé.'
    elif do == 'membre':
        comptes.membres(cfg, f.get('groupe'), f.get('nom'), f.get('sens') == 'ajouter')
        msg = 'Membres du groupe mis à jour.'
    else:
        return [(False, 'Action inconnue.')]
    audit(q.user, 'comptes : ' + do, f.get('nom', ''))
    return [(True, msg)]


# ================================================================== réglages du serveur, SSH
CHAMPS_SERVEUR = [
    M.C('hostname', 'Nom complet du serveur', 'fqdn', '', 'ex. serveur.inframcie.fr'),
    M.C('domaine', 'Domaine', 'hote', '', 'ex. inframcie.fr'),
    M.C('organisation', 'Organisation', 'texte', ''), M.C('ville', 'Ville', 'texte', ''),
    M.C('dns_amont', 'DNS amont', 'ips', '', 'ex. 192.168.0.2, 1.1.1.1 (NAS Synology en premier)'),
    M.C('fuseau', 'Fuseau horaire', 'texte', 'Europe/Paris'),
    M.C('email_alertes', 'E-mail des alertes', 'email', ''),
    M.C('email_le', 'E-mail Let\'s Encrypt', 'email', '', 'adresse qui ne dépend pas de ce serveur'),
    M.C('smarthost', 'Serveur d\'envoi des alertes (SMTP)', 'texte', '', 'ex. mail.inframcie.fr (MCIE Mail) ; vide : localhost'),
    M.C('smarthost_port', 'Port SMTP', 'port', 587), M.C('smarthost_user', 'Compte SMTP', 'texte', ''), M.C('smarthost_mdp', 'Mot de passe SMTP', 'mdp', ''),
    M.C('journal_max_mo', 'Taille maximale des journaux (Mo)', 'entier', 1000, '', mini=100, maxi=100000),
]
CHAMPS_ADMIN = [M.C('port', 'Port du portail d\'administration', 'port', 10990, 'défaut MCIE : 10990 (MCIE Mail : 10999)'),
                M.C('reseaux_confiance', 'Réseaux de confiance', 'cidrs', '', 'seuls ces réseaux et la zone verte voient le portail et SSH'),
                M.C('session_min', 'Déconnexion après (minutes d\'inactivité)', 'entier', 60, '', mini=5, maxi=1440)]
CHAMPS_SSH = [M.C('ssh_port', 'Port SSH', 'port', 22),
              M.C('ssh_root', 'Connexion root', 'choix', 'oui', '', choix=[('oui', 'autorisée'), ('cle', 'par clé seulement'), ('non', 'interdite')]),
              M.C('ssh_mdp', 'Connexion par mot de passe', 'bool', True, 'sinon, clés SSH seulement')]


@route('/serveur')
def p_serveur(q):
    h = carte('Identité et alertes', form('/serveur', q.sess, cache(do='serveur') + formulaire(CHAMPS_SERVEUR, q.cfg['serveur'])))
    h += carte('Portail d\'administration', form('/serveur', q.sess, cache(do='admin') + formulaire(CHAMPS_ADMIN, q.cfg['admin'])) +
               '<p class="help">Un changement de port prend effet au redémarrage du portail (fait automatiquement).</p>')
    h += carte('Alerte d\'essai', form('/serveur', q.sess, cache(do='essai'), 'Envoyer un e-mail d\'essai', cls='sec'))
    return P_(q, 'Réglages du serveur', h)


@route('/serveur', action=True)
def a_serveur(q):
    do = q.f.get('do')
    if do == 'serveur':
        q.cfg['serveur'].update(lire_formulaire(CHAMPS_SERVEUR, q.f, '', q.cfg['serveur']))
    elif do == 'admin':
        ancien = port(q.cfg, 'admin')
        q.cfg['admin'].update(lire_formulaire(CHAMPS_ADMIN, q.f, '', q.cfg['admin']))
        if port(q.cfg, 'admin') != ancien:
            modifie(q)
            q.redemarrer = True
            return [(True, 'Port changé : appliquez, puis reconnectez-vous sur https://IP:%d.' % port(q.cfg, 'admin'))]
    elif do == 'essai':
        from .server import envoyer_alerte
        ok, msg = envoyer_alerte(q.cfg, 'Essai', 'Message d\'essai de MCIE Server (%s).' % gen.fqdn(q.cfg))
        return [(ok, msg)]
    modifie(q)
    audit(q.user, 'réglages ' + do)
    return [(True, 'Enregistré : cliquez sur « Appliquer maintenant ».')]


@route('/ssh')
def p_ssh(q):
    rc, out = run(['who', '-u'], ro=True, timeout=10)
    return P_(q, 'SSH', carte('Réglages SSH', form('/ssh', q.sess, formulaire(CHAMPS_SSH, q.cfg['serveur']))) +
              carte('Sessions ouvertes', '<pre>%s</pre>' % e(out or 'aucune')))


@route('/ssh', action=True)
def a_ssh(q):
    q.cfg['serveur'].update(lire_formulaire(CHAMPS_SSH, q.f))
    modifie(q)
    return [(True, 'Enregistré : cliquez sur « Appliquer maintenant ».')]


# ================================================================== réseau
@route('/reseau')
def p_reseau(q):
    cfg = q.cfg
    det = systeme.interfaces_detectees()
    lignes = ''.join('<tr><td><b>%s</b></td><td>%s</td><td>%s%s</td><td>%s</td><td><code>%s</code></td></tr>' % (
        e(i['nom']), e(i['type']), pastille('ok' if i['etat'] == 'up' else 'ko'), e(i['etat']), e(', '.join(i['adresses'])), e(i['mac'])) for i in det)
    h = carte('Interfaces détectées', '<table><tr><th>Nom</th><th>Type</th><th>État</th><th>Adresses</th><th>MAC</th></tr>%s</table>%s' % (
        lignes, form('/reseau', q.sess, cache(do='importer'), 'Reprendre ces interfaces dans MCIE (zone verte, adresses actuelles)', cls='sec')))
    spec = {'titre': 'Interfaces gérées par MCIE (zones)', 'id': 'nom', 'champs': systeme.CHAMPS_INTERFACE}
    h += carte('Zones', '<p class="help">Vert : réseau local · rouge : Internet · bleu : invités · orange : DMZ. Les zones commandent le pare-feu, le DHCP, Samba.</p>' +
               tableau(spec, cfg['reseau'].get('interfaces', []), q.sess, '/reseau', 'interfaces'))
    h += carte('Routes statiques', tableau({'titre': 'Routes', 'id': 'reseau', 'champs': systeme.CHAMPS_ROUTE}, cfg['reseau'].get('routes', []), q.sess, '/reseau', 'routes'))
    h += carte('Configuration IP', form('/reseau', q.sess, cache(do='gestion') + case(
        'appliquer_reseau', 'MCIE Server écrit /etc/network/interfaces (adresses, VLAN, ponts, agrégats, PPPoE)', cfg['reseau'].get('appliquer_reseau'),
        'Sinon, seules les zones servent (pare-feu, DHCP…) et l\'adressage reste celui de Debian / NetworkManager. '
        'Chaque changement d\'adresse se confirme : sans confirmation sous 3 minutes, retour automatique.')))
    return P_(q, 'Réseau', h)


@route('/reseau', action=True)
def a_reseau(q):
    r = q.cfg['reseau']
    do = q.f.get('do')
    if do == 'importer':
        gw, dev = systeme.passerelle_actuelle()
        r['interfaces'] = [{'nom': i['nom'], 'type': 'ethernet', 'role': 'vert', 'mode': 'statique' if i['adresses'] else 'dhcp',
                            'adresse': (i['adresses'] or [''])[0], 'passerelle': gw if i['nom'] == dev else '', 'membres': '', 'vlan': 0,
                            'pppoe_user': '', 'pppoe_mdp': ''} for i in systeme.interfaces_detectees() if i['type'] in ('ethernet', 'vlan', 'bond', 'bridge')]
        msg = '%d interface(s) reprise(s) en zone verte.' % len(r['interfaces'])
    elif do == 'gestion':
        r['appliquer_reseau'] = bool(q.f.get('appliquer_reseau'))
        msg = 'Enregistré.'
    elif q.f.get('liste') in ('interfaces', 'routes'):
        nom = q.f['liste']
        spec = {'id': 'nom' if nom == 'interfaces' else 'reseau', 'champs': systeme.CHAMPS_INTERFACE if nom == 'interfaces' else systeme.CHAMPS_ROUTE}
        tmp = {'listes': {nom: r.setdefault(nom, [])}}
        msg = editer_liste(tmp, spec, nom, q.f)
    else:
        return [(False, 'Action inconnue.')]
    modifie(q)
    audit(q.user, 'réseau ' + str(do), q.f.get('ident', ''))
    return [(True, msg + ' Cliquez sur « Appliquer maintenant ».')]


# ================================================================== certificats
@route('/certificats')
def p_certificats(q):
    ci = certificats.infos()
    if ci:
        h = '<table><tr><td>Sujet</td><td>%s</td></tr><tr><td>Émetteur</td><td>%s%s</td></tr><tr><td>Noms</td><td>%s</td></tr><tr><td>Expire</td><td>%s (%s jours)</td></tr></table>' % (
            e(ci['sujet']), e(ci['emetteur']), ' <span class="badge">auto-signé</span>' if ci['autosigne'] else '', e(ci['noms']), e(ci['fin']), e(ci.get('jours')))
    else:
        h = '<p class="ko">Aucun certificat.</p>'
    h += form('/certificats', q.sess, cache(do='autosigne'), 'Recréer un certificat auto-signé', 'Remplacer le certificat actuel par un certificat auto-signé ?', 'sec')
    noms = [gen.fqdn(q.cfg)]
    corps = carte('Certificat du serveur (portail, Apache, FTPS, XMPP)', h)
    corps += carte('Let\'s Encrypt', form('/certificats', q.sess, cache(do='le') + champ('noms', 'Noms (séparés par des virgules)', ', '.join(noms), aide='le premier devient le certificat du serveur s\'il s\'agit du nom du serveur') +
                                                 champ('email', 'E-mail', q.cfg['serveur'].get('email_le', ''), aide='hors de ce serveur (Gmail…)'), 'Demander le certificat') +
                   '<p class="help">Prérequis : enregistrements DNS A vers l\'adresse publique, redirection du port 80 de la box vers ce serveur. Renouvellement automatique (certbot.timer).</p>'
                   '<p>Certificats Let\'s Encrypt présents : %s</p>' % e(', '.join(certificats.lister_letsencrypt()) or 'aucun'))
    corps += carte('Importer un certificat', form('/certificats', q.sess, cache(do='importer') + fichier('crt', 'Certificat (PEM, chaîne complète)', '.crt,.pem,.cer') +
                                                  fichier('key', 'Clé privée (PEM)', '.key,.pem'), 'Importer', fichiers=True))
    return P_(q, 'Certificats', suivi_job('certificat', 'Let\'s Encrypt') + corps)


@route('/certificats', action=True)
def a_certificats(q):
    do = q.f.get('do')
    if do == 'autosigne':
        ok, msg = certificats.autosigne(q.cfg, forcer=True)
        q.redemarrer = ok
        return [(ok, msg)]
    if do == 'le':
        noms = [valider('fqdn', n, 'Nom') for n in re.split(r'[\s,;]+', q.f.get('noms', '')) if n]
        ok = job_start('certificat', certificats.etapes_letsencrypt(q.cfg, noms, q.f.get('email', '')))
        q.cfg['serveur']['email_le'] = q.f.get('email', '')
        save_cfg(q.cfg)
        audit(q.user, 'Let\'s Encrypt', ', '.join(noms))
        return [(ok, 'Demande lancée.' if ok else 'Une demande est déjà en cours.')]
    if do == 'importer':
        msg = certificats.importer(q.files.get('crt', b''), q.files.get('key', b''))
        q.redemarrer = True
        audit(q.user, 'import de certificat')
        return [(True, msg)]
    return [(False, 'Action inconnue.')]


# ================================================================== services, stockage
@route('/services')
def p_services(q):
    svcs = ['mcie-server-admin', 'ssh', 'nftables', 'cron', 'systemd-journald', 'systemd-timesyncd']
    for m in M.CATALOGUE:
        d = q.cfg['modules'][m['cle']]
        if d.get('installe'):
            svcs += M.services(m, d['reglages'])
    lignes = ''
    for s in dict.fromkeys(svcs):
        lignes += '<tr><td><b>%s</b></td><td>%s</td><td class="act">%s %s %s</td></tr>' % (
            e(s), etat_svc(s), bouton_action('/services', q.sess, 'Redémarrer', do='restart', svc=s),
            bouton_action('/services', q.sess, 'Arrêter', 'Arrêter %s ?' % s, do='stop', svc=s), bouton_action('/services', q.sess, 'Démarrer', do='start', svc=s))
    return P_(q, 'Services', carte('Services', '<table class="tbl"><tr><th>Service</th><th>État</th><th></th></tr>%s</table>' % lignes))


@route('/services', action=True)
def a_services(q):
    s, do = q.f.get('svc', ''), q.f.get('do')
    if do not in ('restart', 'stop', 'start') or not re.match(r'^[A-Za-z0-9@_.-]+$', s):
        return [(False, 'Action inconnue.')]
    if s == 'mcie-server-admin' and do == 'stop':
        return [(False, 'Le portail ne peut pas s\'arrêter lui-même.')]
    rc, out = run(['systemctl', do, s], timeout=120)
    audit(q.user, 'service %s' % do, s)
    return [(rc == 0, '%s : %s' % (s, 'fait' if rc == 0 else out[-200:]))]


@route('/stockage')
def p_stockage(q):
    rc, blk = run(['lsblk', '-o', 'NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS,MODEL'], ro=True, timeout=10)
    md = lire('/proc/mdstat')
    chemin = q.query.get('chemin', '/')
    if not re.match(r'^/[A-Za-z0-9._/ -]*$', chemin):
        chemin = '/'
    du = ''
    if q.query.get('analyser'):
        tot = systeme.utilisation_disque(chemin)
        mx = tot[0][0] if tot else 1
        du = '<table>%s</table>' % ''.join('<tr><td><a href="/stockage?analyser=1&chemin=%s">%s</a></td><td>%.1f Go</td><td class="w40">%s</td></tr>' % (
            e(p), e(p), k / 1048576, jauge(int(100 * k / mx))) for k, p in tot)
    smart = ''
    rc, scan = run(['smartctl', '--scan'], ro=True, timeout=10)
    for l in scan.splitlines()[:6]:
        dev = l.split()[0]
        rc, out = run(['smartctl', '-H', dev], ro=True, timeout=20)
        smart += '<tr><td>%s</td><td>%s</td></tr>' % (e(dev), '<span class="ok">bon</span>' if 'PASSED' in out or ': OK' in out else e(out.splitlines()[-1] if out else '?'))
    h = carte('Disques et partitions', '<pre>%s</pre>' % e(blk)) + carte('Santé des disques (SMART)', '<table>%s</table>' % smart if smart else '<p class="help">Module « Statistiques » (smartmontools) requis.</p>')
    if 'md' in md:
        h += carte('RAID logiciel', '<pre>%s</pre>' % e(md))
    h += carte('Analyseur de disque', '<form method="get" action="/stockage"><input type="hidden" name="analyser" value="1">%s<button>Analyser</button></form>%s' % (
        champ('chemin', 'Dossier', chemin), du))
    return P_(q, 'Stockage et disques', h)


# ================================================================== mises à jour, journaux
@route('/mises-a-jour')
def p_maj(q):
    paq, secu = systeme.maj_disponibles()
    h = carte('%d mise(s) à jour disponible(s), dont %d de sécurité' % (len(paq), secu), '<p>%s</p>%s' % (
        e(', '.join(paq[:200]) or 'Système à jour.'), form('/mises-a-jour', q.sess, '', 'Installer les mises à jour', 'Installer toutes les mises à jour Debian ?')))
    h += '<p class="help">Correctifs de sécurité automatiques chaque nuit : module <a href="/m/majauto">Mises à jour automatiques</a>. '
    h += 'MCIE Server lui-même : <a href="/mise-a-jour">Aide › Mise à jour (GitHub)</a>.</p>'
    return P_(q, 'Mises à jour', suivi_job('maj', 'Mise à jour') + h)


@route('/mises-a-jour', action=True)
def a_maj(q):
    from .core import APT_ENV
    ok = job_start('maj', [('apt-get update', ['apt-get', 'update', '-q'], APT_ENV),
                           ('apt-get full-upgrade', ['apt-get', 'full-upgrade', '-y', '-q', '-o', 'Dpkg::Options::=--force-confold'], APT_ENV),
                           ('redémarrage nécessaire ?', ['sh', '-c', 'test -f /var/run/reboot-required && echo "Redémarrage du serveur conseillé." || echo "Pas de redémarrage nécessaire."'], None)])
    audit(q.user, 'mises à jour Debian')
    return [(ok, 'Mise à jour lancée.')]


@route('/journaux')
def p_journaux(q):
    unites = ['', 'mcie-server-admin', 'ssh', 'nftables', 'kernel']
    for m in M.CATALOGUE:
        if q.cfg['modules'][m['cle']].get('installe'):
            unites += M.services(m, q.cfg['modules'][m['cle']]['reglages'])
    u = q.query.get('unite', '')
    u = u if u in unites else ''
    pr = q.query.get('priorite', '')
    pr = pr if pr in ('', 'err', 'warning', 'info') else ''
    cherche = re.sub(r'[^\w .:@/-]', '', q.query.get('cherche', ''))[:60]
    if u == 'kernel':
        rc, out = run(['journalctl', '-k', '--no-pager', '-o', 'short-iso', '-n', '300'] + (['-g', cherche] if cherche else []), ro=True, timeout=20)
    else:
        out = systeme.journaux(u, 300, pr, cherche)
    f = '<form method="get" action="/journaux" class="row">%s%s%s<div><button>Afficher</button></div></form>' % (
        liste('unite', 'Service', [(x, x or 'tous') for x in dict.fromkeys(unites)], u),
        liste('priorite', 'Gravité', [('', 'toutes'), ('err', 'erreurs'), ('warning', 'avertissements et plus'), ('info', 'informations et plus')], pr),
        champ('cherche', 'Rechercher', cherche))
    return P_(q, 'Journaux', carte('Journal système', f + '<pre class="hpre">%s</pre>' % e(out or '(vide)')))


# ================================================================== appliquer
@route('/appliquer')
def p_appliquer(q):
    lots = apply.lots(q.cfg)
    li = ''
    for cle, fn in lots:
        try:
            b = fn(q.cfg)
            fic = ', '.join(c for c, _, _ in b['fichiers']) or '—'
        except Exception as ex:  # noqa
            fic = 'erreur : %s' % ex
        li += '<tr><td><b>%s</b></td><td><code>%s</code></td></tr>' % (e(M.PAR_CLE[cle]['titre'] if cle in M.PAR_CLE else cle.capitalize()), e(fic))
    h = carte('Ce qui sera écrit', '<table>%s</table>%s' % (li, form('/appliquer', q.sess, cache(do='appliquer'), 'Appliquer maintenant',
                                                                       'Écrire la configuration, vérifier et redémarrer les services ?')))
    h += '<p class="help">Chaque fichier est vérifié (nft -c, testparm, apachectl, dnsmasq --test, squid -k parse…) ; en cas d\'erreur, l\'ancien est remis. '
    h += 'Réseau et pare-feu : retour automatique après 3 minutes sans confirmation.</p>'
    return P_(q, 'Appliquer la configuration', suivi_job('appliquer', 'Application') + h)


@route('/appliquer', action=True)
def a_appliquer(q):
    do = q.f.get('do', 'appliquer')
    if do == 'confirmer':
        apply.confirmer()
        audit(q.user, 'confirmation réseau / pare-feu')
        return [(True, 'Réglages conservés.')]
    if do == 'annuler':
        r = apply.retour_en_attente()
        if r:
            apply.confirmer()
            ok, msg = apply.retour_arriere(r['dossier'])
            return [(ok, msg)]
        return [(False, 'Aucun retour en attente.')]
    ok = job_start('appliquer', [('application', lambda: '\n'.join(('✓ ' if o else '✗ ') + t for o, t in apply.appliquer()), None)])
    audit(q.user, 'appliquer')
    return [(ok, 'Application lancée : suivez le déroulement.' if ok else 'Application déjà en cours.')]


# ================================================================== administrateurs, audit
@route('/securite')
def p_securite(q):
    cfg = q.cfg
    lignes = ''.join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td class="act">%s</td></tr>' % (
        e(a['user']), '<span class="ok">activée</span>' if a.get('totp') else '<span class="warn">non</span>', 'initial' if a.get('defaut') else 'personnel',
        bouton_action('/securite', q.sess, 'Supprimer', 'Supprimer l\'administrateur %s ?' % a['user'], 'danger mini', do='supprimer', user=a['user'])
        if a['user'] != q.user else '') for a in cfg['admins'])
    h = carte('Administrateurs', '<table class="tbl"><tr><th>Identifiant</th><th>Double authentification</th><th>Mot de passe</th><th></th></tr>%s</table>' % lignes)
    h += carte('Changer mon mot de passe', form('/securite', q.sess, cache(do='mdp') + champ('ancien', 'Mot de passe actuel', '', 'password') +
                                                  champ('nouveau', 'Nouveau (12 caractères min.)', '', 'password', minlength='12', data_longueur='12') +
                                                  champ('confirm', 'Répétez', '', 'password', data_repete='nouveau')))
    moi = next((a for a in cfg['admins'] if a['user'] == q.user), {})
    if moi.get('totp'):
        h += carte('Double authentification', '<p class="ok">Activée pour %s.</p>%s' % (e(q.user), form('/securite', q.sess, cache(do='2fa_off'), 'Désactiver', 'Désactiver la double authentification ?', 'danger')))
    else:
        sec = q.sess.setdefault('totp_tmp', totp_nouveau())
        uri = 'otpauth://totp/MCIE%%20Server:%s?secret=%s&issuer=MCIE%%20Server' % (q.user, sec)
        rc, svg = run(['qrencode', '-t', 'SVG', '-o', '-', uri], ro=True, timeout=10)
        h += carte('Activer la double authentification', '<p>Scannez avec une application TOTP (Google Authenticator, Aegis, FreeOTP…) ou saisissez la clé <code>%s</code>.</p>%s%s' % (
            e(sec), '<div class="qr">%s</div>' % svg if rc == 0 and svg.lstrip().startswith('<') else '',
            form('/securite', q.sess, cache(do='2fa_on') + champ('code', 'Code à 6 chiffres affiché', '', inputmode='numeric'), 'Activer')))
    h += carte('Nouvel administrateur', form('/securite', q.sess, cache(do='ajouter') + champ('user', 'Identifiant') +
                                             champ('mdp', 'Mot de passe (12 caractères min.)', '', 'password', data_longueur='12')))
    return P_(q, 'Comptes admin et 2FA', h)


@route('/securite', action=True)
def a_securite(q):
    from .core import check_admin, totp_ok
    cfg, f, do = q.cfg, q.f, q.f.get('do')
    moi = next((a for a in cfg['admins'] if a['user'] == q.user), None)
    if do == 'mdp':
        if not moi or not check_admin(f.get('ancien', ''), moi['hash']):
            return [(False, 'Mot de passe actuel incorrect.')]
        if len(f.get('nouveau', '')) < 12 or f.get('nouveau') != f.get('confirm'):
            return [(False, 'Nouveau mot de passe : 12 caractères minimum, identique dans les deux champs.')]
        moi['hash'], moi['defaut'] = hash_admin(f['nouveau']), False
    elif do == '2fa_on':
        sec = q.sess.get('totp_tmp')
        if not sec or not totp_ok(sec, f.get('code')):
            return [(False, 'Code incorrect : vérifiez l\'heure du téléphone.')]
        moi['totp'] = sec
        q.sess.pop('totp_tmp', None)
    elif do == '2fa_off':
        moi['totp'] = ''
    elif do == 'ajouter':
        u = valider('nom', f.get('user'), 'Identifiant')
        if any(a['user'] == u for a in cfg['admins']) or len(f.get('mdp', '')) < 12:
            return [(False, 'Identifiant déjà pris ou mot de passe trop court.')]
        cfg['admins'].append({'user': u, 'hash': hash_admin(f['mdp']), 'totp': '', 'defaut': False, 'premiere': True})
    elif do == 'supprimer':
        if f.get('user') == q.user:
            return [(False, 'Vous ne pouvez pas vous supprimer vous-même.')]
        cfg['admins'] = [a for a in cfg['admins'] if a['user'] != f.get('user')]
    else:
        return [(False, 'Action inconnue.')]
    save_cfg(cfg)
    audit(q.user, 'sécurité : ' + do, f.get('user', ''))
    return [(True, 'Enregistré.')]


@route('/audit')
def p_audit(q):
    lignes = ''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % tuple(e(x) for x in l[:4]) for l in audit_lire(400))
    return P_(q, 'Journal d\'audit', carte('Actions des administrateurs', '<table><tr><th>Date</th><th>Qui</th><th>Action</th><th>Détail</th></tr>%s</table>' % lignes))


# ================================================================== aide
DOC_DIR = '/usr/share/doc/mcie-server'


@route('/documentation')
def p_doc(q):
    try:
        fic = sorted(os.listdir(P(DOC_DIR)))
    except OSError:
        fic = []
    pdf = [x for x in fic if x.endswith('.pdf')]
    htm = [x for x in fic if x.endswith('.html')]
    li = ''.join('<tr><td>%s</td><td>%s %s</td></tr>' % (
        e(x[:-4].replace('mcie-server-', '').replace('-', ' ')), '<a href="/doc/%s" target="_blank">PDF</a>' % e(x),
        '· <a href="/doc/%s" target="_blank">HTML</a>' % e(x[:-4] + '.html') if x[:-4] + '.html' in htm else '') for x in pdf)
    return P_(q, 'Documentation et guides', carte('Guides MCIE Server', '<table>%s</table>' % li if li else '<p class="help">Guides absents : réinstallez MCIE Server.</p>') +
              carte('En ligne', '<p><a href="%s" target="_blank" rel="noopener">%s</a> · <a href="%s/issues" target="_blank" rel="noopener">signaler un problème</a> '
                    '(joignez le fichier de <code>sudo mcie-rapport</code>, sans aucun mot de passe).</p>' % (DEPOT, DEPOT, DEPOT)))


@route('/mise-a-jour')
def p_mise_a_jour(q):
    dern = q.sess.get('derniere_version', '')
    h = '<p>Version installée : <b>%s</b>%s</p>' % (VERSION, (' · dernière publiée : <b>%s</b>' % e(dern)) if dern else '')
    h += form('/mise-a-jour', q.sess, cache(do='verifier'), 'Vérifier sur GitHub', cls='sec', inline=True) + ' ' + form(
        '/mise-a-jour', q.sess, cache(do='installer'), 'Mettre à jour depuis GitHub', 'Télécharger et installer la dernière version de MCIE Server ? Le portail redémarre.', inline=True)
    h += '<p class="help">Équivalent en ligne de commande : <code>sudo mcie-mise-a-jour</code>. La configuration est conservée ; une copie de l\'ancienne version est gardée.</p>'
    return P_(q, 'Mise à jour de MCIE Server', suivi_job('mise-a-jour', 'Mise à jour') + carte('GitHub · mcie-project/mcie-server', h))


@route('/mise-a-jour', action=True)
def a_mise_a_jour(q):
    if q.f.get('do') == 'verifier':
        try:
            with urllib.request.urlopen('https://api.github.com/repos/mcie-project/mcie-server/releases/latest', timeout=15) as r:
                v = json.load(r).get('tag_name', '').lstrip('v')
            q.sess['derniere_version'] = v
            return [(True, 'Dernière version publiée : %s%s' % (v, ' (vous êtes à jour)' if v == VERSION else ''))]
        except Exception as ex:  # noqa
            return [(False, 'GitHub injoignable : %s' % ex)]
    ok = job_start('mise-a-jour', [('mcie-mise-a-jour', ['/usr/local/sbin/mcie-mise-a-jour', '--oui'], None)])
    audit(q.user, 'mise à jour GitHub')
    return [(ok, 'Mise à jour lancée.')]

