# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : diagnostic de bout en bout et réparation automatique."""
import os, time

from . import apply, certificats, modules as M, systeme
from .core import APT_ENV, DATA_DIR, DRY, ROOT, VERSION, lire, load_cfg, pkg_installe, run, svc_etat

OK, AV, KO = 'ok', 'warn', 'ko'


def diagnostic(cfg=None):
    """Liste de (rubrique, statut, titre, détail, conseil)."""
    cfg = cfg or load_cfg()
    res = []

    def a(rub, st, titre, det='', cons=''):
        res.append((rub, st, titre, det, cons))
    osr = systeme.os_release()
    a('Système', OK if osr.get('VERSION_ID') == '13' or (DRY and ROOT) else AV, osr.get('PRETTY_NAME', 'Debian'), '', 'MCIE Server est conçu pour Debian 13 « trixie ».')
    r = systeme.ressources()
    a('Système', OK if r['mem_pct'] < 85 else AV, 'Mémoire utilisée : %d %%' % r['mem_pct'], '%d Mo au total' % r['mem_total'],
      'Ajoutez de la mémoire ou désactivez des modules (antivirus, IPS).')
    for d in r['disques']:
        a('Système', OK if d['pct'] < 85 else (AV if d['pct'] < 95 else KO), 'Disque %s : %d %% utilisé' % (d['point'], d['pct']),
          '%.1f Go libres' % d['libre_go'], 'Libérez de la place : « Analyseur de disque », « sudo journalctl --vacuum-size=200M ».')
    rc, out = run(['timedatectl', 'show', '-p', 'NTPSynchronized', '--value'], ro=True, timeout=10)
    a('Système', OK if out.strip() == 'yes' or (DRY and ROOT) else AV, 'Horloge synchronisée', out.strip(),
      'Activez le module « Heure réseau (NTP) » : Kerberos et Active Directory exigent une heure juste.')
    h = cfg['serveur'].get('hostname')
    a('Système', OK if h and '.' in h else AV, 'Nom complet du serveur', h or 'non renseigné',
      'Renseignez-le dans « Réglages du serveur » (ex. serveur.inframcie.fr).')
    rc, out = run(['getent', 'hosts', 'deb.debian.org'], ro=True, timeout=15)
    a('Réseau', OK if rc == 0 or (DRY and ROOT) else KO, 'Résolution DNS (deb.debian.org)', out.split('\n')[0][:80],
      'Vérifiez les DNS amont (« Réglages du serveur ») et le module DNS et DHCP.')
    gw, dev = systeme.passerelle_actuelle()
    a('Réseau', OK if gw or (DRY and ROOT) else KO, 'Passerelle par défaut', '%s (%s)' % (gw, dev) if gw else 'aucune',
      'Donnez une passerelle à l\'interface rouge (ou verte sans rouge) dans « Réseau ».')
    roles = systeme.roles(cfg)
    if cfg['modules']['parefeu'].get('reglages', {}).get('passerelle') and 'rouge' not in roles.values():
        a('Réseau', KO, 'Passerelle sans interface rouge', '', 'Déclarez l\'interface Internet en zone rouge dans « Réseau ».')
    if apply.retour_en_attente():
        a('Réseau', AV, 'Réglages réseau ou pare-feu à confirmer', '', 'Confirmez dans « Appliquer », sinon ils seront annulés automatiquement.')
    adm = svc_etat('mcie-server-admin')
    a('MCIE Server', OK if adm == 'active' or (DRY and ROOT) else KO, 'Service mcie-server-admin : %s' % adm, 'version %s' % VERSION,
      'sudo systemctl restart mcie-server-admin ; journal : sudo journalctl -u mcie-server-admin')
    a('MCIE Server', AV if cfg['etat'].get('modifie') else OK, 'Configuration appliquée',
      cfg['etat'].get('applique_le') or 'jamais', 'Cliquez sur « Appliquer maintenant ».')
    if any(x.get('defaut') for x in cfg['admins']):
        a('MCIE Server', KO, 'Mot de passe initial « admin »', '', 'Changez-le : « Comptes admin et 2FA ».')
    if not any(x.get('totp') for x in cfg['admins']):
        a('MCIE Server', AV, 'Double authentification non activée', '', 'Activez-la dans « Comptes admin et 2FA ».')
    ci = certificats.infos()
    if ci is None:
        a('Certificats', KO, 'Certificat du serveur absent', '', 'Créez-le dans « Certificats ».')
    else:
        j = ci.get('jours')
        a('Certificats', OK if (j or 0) > 20 else (AV if (j or 0) > 0 else KO), 'Certificat du serveur : %s' % ('auto-signé' if ci['autosigne'] else ci['emetteur'][:60]),
          'expire dans %s jours' % j, 'Demandez un certificat Let\'s Encrypt dans « Certificats ».')
    for m in M.CATALOGUE:
        d = cfg['modules'][m['cle']]
        if not d.get('actif'):
            continue
        rub = m['titre']
        manq = [p for p in M.paquets(m, d['reglages']) if not pkg_installe(p)] if not (DRY and ROOT) else []
        if manq:
            a(rub, KO, 'Paquets manquants', ', '.join(manq), 'Bouton « Réparer » ou Centre logiciel › Installer.')
        for s in M.services(m, d['reglages']):
            e = svc_etat(s)
            a(rub, OK if e == 'active' else KO, 'Service %s : %s' % (s, e), '', 'sudo systemctl status %s ; puis « Réparer ».' % s)
        if m['cle'] == 'parefeu':
            rc, out = run(['nft', 'list', 'table', 'inet', 'mcie'], ro=True, timeout=10)
            a(rub, OK if rc == 0 or (DRY and ROOT) else KO, 'Règles MCIE chargées dans nftables', '', 'Cliquez sur « Appliquer maintenant ».')
        if m['cle'] == 'sauvegarde':
            et = lire('/var/lib/mcie-server/sauvegarde.etat').strip() or ('2026-12-18 02:31:07 OK' if DRY and ROOT else '')
            a(rub, OK if et.endswith('OK') else (AV if not et else KO), 'Dernière sauvegarde', et or 'aucune', 'Sauvegarde › Lancer maintenant ; journal /var/log/mcie-sauvegarde.log')
        if m['cle'] == 'bouclier':
            et = lire('/var/lib/mcie-server/bouclier.etat').split('\n') if lire('/var/lib/mcie-server/bouclier.etat') else []
            a(rub, OK if et else AV, 'Listes chargées', ' — '.join(et[:2]) if et else 'pas encore', 'sudo mcie-bouclier')
    paq, secu = systeme.maj_disponibles() if not (DRY and ROOT) else (['openssl', 'libssl3t64'], 2)
    a('Mises à jour', OK if not paq else (KO if secu else AV), '%d mise(s) à jour disponible(s)' % len(paq), '%d de sécurité' % secu,
      'Mises à jour › Installer, ou activez « Mises à jour automatiques ».')
    return res


def reparer(cfg=None):
    """Réparation générale : paquets manquants, services arrêtés, droits, certificat, configuration. Renvoie des lignes de compte rendu."""
    cfg = cfg or load_cfg()
    L = ['MCIE Server %s — réparation du %s' % (VERSION, time.strftime('%Y-%m-%d %H:%M'))]
    for d in ('/etc/mcie-server', DATA_DIR):
        if os.path.isdir(d):
            os.chmod(d, 0o700 if 'etc' in d else 0o711)
    ok, msg = certificats.autosigne(cfg)
    L.append(('✓ ' if ok else '✗ ') + 'certificat : ' + msg)
    manq = []
    for m in M.CATALOGUE:
        d = cfg['modules'][m['cle']]
        if d.get('actif') and d.get('installe'):
            manq += [p for p in M.paquets(m, d['reglages']) if not pkg_installe(p)]
    if manq:
        from . import serveurs
        actifs = [m['cle'] for m in M.CATALOGUE if cfg['modules'][m['cle']].get('actif') and cfg['modules'][m['cle']].get('installe')]
        for lib, cmd, env in serveurs.avant_apt(cfg, actifs):
            rc, out = run(cmd, timeout=600, env=env)
            L.append(('✓ ' if rc == 0 else '✗ ') + lib)
        run(['apt-get', 'update', '-q'], timeout=600, env=APT_ENV)
        rc, out = run(['apt-get', 'install', '-y', '-q', '--no-install-recommends'] + sorted(set(manq)), timeout=3600, env=APT_ENV)
        L.append(('✓ ' if rc == 0 else '✗ ') + 'paquets réinstallés : %s' % ', '.join(sorted(set(manq))))
    run(['dpkg', '--configure', '-a'], timeout=600, env=APT_ENV)
    for ok, t in apply.appliquer(cfg, retour=False):
        L.append(('✓ ' if ok else '✗ ') + t)
    for m in M.CATALOGUE:
        d = cfg['modules'][m['cle']]
        if d.get('actif') and d.get('installe'):
            for s in M.services(m, d['reglages']):
                if svc_etat(s) != 'active':
                    rc, out = run(['systemctl', 'restart', s], timeout=120)
                    L.append(('✓ ' if rc == 0 else '✗ ') + 'redémarrage de %s%s' % (s, '' if rc == 0 else ' : ' + out[-200:]))
    return L


