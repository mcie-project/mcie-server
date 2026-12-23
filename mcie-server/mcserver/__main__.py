# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""Point d'entrée : python3 -m mcserver [options] (commande installée : mcie-server)."""
import argparse, os, sys

from . import apply, checks, core, modules as M, systeme
from .core import APT_ENV, VERSION, Invalide, hash_admin, load_cfg, run, save_cfg


def installer_modules(cles):
    cfg = load_cfg()
    for c in cles:
        if c not in M.PAR_CLE:
            print('Module inconnu : %s (connus : %s)' % (c, ', '.join(M.PAR_CLE)))
            return 1
    cles = M.avec_dependances(cles)
    paq = sorted(set(p for c in cles for p in M.paquets(M.PAR_CLE[c], cfg['modules'][c]['reglages'])))
    from . import serveurs
    if not etapes(serveurs.avant_apt(cfg, cles)):
        return 1
    if paq:
        print('== Paquets : %s' % ' '.join(paq), flush=True)
        run(['apt-get', 'update', '-q'], timeout=900, env=APT_ENV)
        rc, out = run(['apt-get', 'install', '-y', '-q', '--no-install-recommends'] + paq, timeout=7200, env=APT_ENV)
        print(out[-3000:])
        if rc != 0:
            print('Installation des paquets en échec (code %s).' % rc)
            return 1
    if not etapes(serveurs.apres_apt(cfg, cles)):
        return 1
    cfg = load_cfg()
    for c in cles:
        cfg['modules'][c]['installe'] = cfg['modules'][c]['actif'] = True
    save_cfg(cfg)
    return 0


def etapes(lst):
    """Exécute des étapes (libellé, commande | fonction, env) en console ; False au premier échec."""
    for lib, cmd, env in lst:
        print('== %s' % lib, flush=True)
        if callable(cmd):
            try:
                print(cmd())
            except Exception as ex:  # noqa
                print('Échec : %s' % ex)
                return False
            continue
        rc, out = run(cmd, timeout=3600, env=env)
        if out:
            print(out[-2000:])
        if rc != 0:
            print('Échec (code %s).' % rc)
            return False
    return True


def assistant():
    """Assistant en console (serveur sans interface graphique) : sudo mcie-config."""
    cfg = load_cfg()
    s = cfg['serveur']

    def demander(lib, defaut, typ='texte'):
        while True:
            v = input('%s [%s] : ' % (lib, defaut)).strip() or defaut
            try:
                return core.valider(typ, v, lib)
            except Invalide as ex:
                print('  ' + str(ex))
    print('MCIE Server %s — configuration en console (Entrée = valeur proposée)\n' % VERSION)
    s['hostname'] = demander('Nom complet du serveur', s.get('hostname') or 'serveur.inframcie.fr', 'fqdn')
    s['domaine'] = demander('Domaine', s.get('domaine') or s['hostname'].split('.', 1)[1], 'hote')
    s['dns_amont'] = demander('DNS amont (NAS en premier)', s.get('dns_amont') or '192.168.0.2, 1.1.1.1', 'ips')
    s['email_alertes'] = demander('E-mail des alertes (facultatif)', s.get('email_alertes') or '', 'texte')
    det = systeme.interfaces_detectees()
    print('\nInterfaces : ' + ', '.join('%s (%s)' % (i['nom'], ', '.join(i['adresses']) or 'sans adresse') for i in det))
    gw, dev = systeme.passerelle_actuelle()
    rouge = input('Interface Internet (zone rouge) si ce serveur est la passerelle [aucune] : ').strip()
    cfg['reseau']['interfaces'] = [{'nom': i['nom'], 'type': 'ethernet', 'role': 'rouge' if i['nom'] == rouge else 'vert',
                                    'mode': 'statique' if i['adresses'] else 'dhcp', 'adresse': (i['adresses'] or [''])[0],
                                    'passerelle': gw if i['nom'] == dev else '', 'membres': '', 'vlan': 0, 'pppoe_user': '', 'pppoe_mdp': ''} for i in det]
    if rouge:
        cfg['modules']['parefeu']['reglages']['passerelle'] = True
    save_cfg(cfg)
    from .pages import PROFILS
    print('\nProfils : ' + ' · '.join('%s = %s' % (k, v[0]) for k, v in PROFILS.items()))
    p = input('Profil à installer [aucun] : ').strip()
    if p in PROFILS:
        if installer_modules(PROFILS[p][1]) != 0:
            return 1
    from . import certificats
    certificats.autosigne(load_cfg())
    print('\n== Application')
    for ok, t in apply.appliquer(load_cfg(), retour=False):
        print(('✓ ' if ok else '✗ ') + t)
    print('\nPortail : https://%s:%d' % (systeme.ip_principale(), core.port(load_cfg(), 'admin')))
    return 0


def main():
    ap = argparse.ArgumentParser(prog='mcie-server', description='MCIE Server %s : serveur d\'infrastructure Debian 13 (successeur libre de NethServer 7)' % VERSION)
    ap.add_argument('--bind', default='0.0.0.0')
    ap.add_argument('--port', type=int, default=0, help='port du portail (défaut : réglage, 10990)')
    ap.add_argument('--cert', default='/etc/ssl/mcie-server/serveur.crt')
    ap.add_argument('--key', default='/etc/ssl/mcie-server/serveur.key')
    ap.add_argument('--no-tls', action='store_true', help='HTTP simple (essais)')
    ap.add_argument('--version', action='store_true')
    ap.add_argument('--set-password', action='store_true', help='crée ou modifie un administrateur (--user) puis quitte')
    ap.add_argument('--user', default='admin')
    ap.add_argument('--password-env', default='', help='variable d\'environnement contenant le mot de passe (avec --set-password)')
    ap.add_argument('--mot-de-passe-defaut', action='store_true', help='administrateur --user avec le mot de passe initial « admin » (à changer à la première connexion)')
    ap.add_argument('--mdp-defaut', action='store_true', help='code 0 si un administrateur a encore le mot de passe initial')
    ap.add_argument('--a-admin', action='store_true', help='code 0 si un administrateur existe')
    ap.add_argument('--apply', action='store_true', help='applique la configuration puis quitte')
    ap.add_argument('--module', default='', help='avec --apply : seulement ces lots (ex. parefeu,dhcpdns)')
    ap.add_argument('--sans-retour', action='store_true', help='avec --apply : pas de retour arrière automatique (console locale)')
    ap.add_argument('--installer-modules', default='', help='installe et active des modules (ex. partages,parefeu) puis quitte')
    ap.add_argument('--profil', default='', help='installe un profil (fichiers, passerelle, ad, web, webcomplet, complet, mcie, applis) puis quitte ; combinable avec --installer-modules')
    ap.add_argument('--hostname', default='')
    ap.add_argument('--domaine', default='')
    ap.add_argument('--diagnostic', action='store_true')
    ap.add_argument('--reparer', action='store_true')
    ap.add_argument('--ports', action='store_true')
    ap.add_argument('--modules', action='store_true', help='liste les modules et leur état')
    ap.add_argument('--retour-arriere', default='', help='(interne) restaure la configuration réseau / pare-feu sauvegardée')
    ap.add_argument('--confirmer', action='store_true', help='garde les derniers réglages réseau / pare-feu (annule le retour arrière)')
    ap.add_argument('--alerte', nargs=2, metavar=('SUJET', 'TEXTE'), help='envoie une alerte par e-mail')
    ap.add_argument('--assistant', action='store_true', help='configuration en console (aussi : sudo mcie-config)')
    ap.add_argument('--certificat', action='store_true', help='crée le certificat auto-signé s\'il manque')
    a = ap.parse_args()
    if a.version:
        print(VERSION)
        return 0
    cfg = load_cfg()
    if a.mdp_defaut:
        return 0 if any(x.get('defaut') for x in cfg['admins']) else 1
    if a.a_admin:
        return 0 if cfg['admins'] else 1
    if a.ports:
        for k, lib in core.PORTS_LIB:
            print('%-6d %s' % (core.port(cfg, k), lib))
        return 0
    if a.modules:
        for m in M.CATALOGUE:
            d = cfg['modules'][m['cle']]
            print('%-12s %-11s %s' % (m['cle'], 'actif' if d.get('actif') and d.get('installe') else ('installé' if d.get('installe') else '-'), m['titre']))
        return 0
    if a.retour_arriere:
        ok, msg = apply.retour_arriere(a.retour_arriere)
        print(msg)
        return 0 if ok else 1
    if a.confirmer:
        apply.confirmer()
        print('Réglages réseau / pare-feu conservés.')
        return 0
    if a.alerte:
        from .server import envoyer_alerte
        ok, msg = envoyer_alerte(cfg, a.alerte[0], a.alerte[1])
        print(msg)
        return 0 if ok else 1
    if a.assistant:
        return assistant()
    if a.certificat:
        from . import certificats
        ok, msg = certificats.autosigne(cfg)
        print(msg)
        return 0 if ok else 1
    if a.hostname or a.domaine:
        if a.hostname:
            cfg['serveur']['hostname'] = core.valider('fqdn', a.hostname, 'Nom complet')
        if a.domaine:
            cfg['serveur']['domaine'] = core.valider('hote', a.domaine, 'Domaine')
        save_cfg(cfg)
        if not (a.apply or a.installer_modules or a.profil):
            return 0
    if a.set_password or a.mot_de_passe_defaut:
        if a.mot_de_passe_defaut:
            mdp, defaut = 'admin', True
        else:
            mdp = os.environ.get(a.password_env, '') if a.password_env else ''
            if not mdp:
                import getpass
                mdp = getpass.getpass('Mot de passe de %s (12 caractères min.) : ' % a.user)
            if len(mdp) < 12:
                print('12 caractères minimum.')
                return 1
            defaut = False
        adm = next((x for x in cfg['admins'] if x['user'] == a.user), None)
        if adm:
            adm.update(hash=hash_admin(mdp), defaut=defaut, premiere=True)
        else:
            cfg['admins'].append({'user': a.user, 'hash': hash_admin(mdp), 'totp': '', 'defaut': defaut, 'premiere': True})
        save_cfg(cfg)
        print('Administrateur %s enregistré.' % a.user)
        return 0
    if a.profil or a.installer_modules:
        from .pages import PROFILS
        cles = (list(PROFILS[a.profil][1]) if a.profil in PROFILS else []) + [x.strip().replace('-', '_') for x in a.installer_modules.split(',') if x.strip()]
        if a.profil == 'ad':
            c2 = load_cfg()
            c2['modules']['annuaire']['reglages']['mode'] = 'ad'
            save_cfg(c2)
        if not cles:
            print('Profil inconnu : %s' % a.profil)
            return 1
        rc = installer_modules(cles)
        if rc != 0:
            return rc
        a.apply = True
    if a.apply:
        from . import certificats
        certificats.autosigne(load_cfg())
        res = apply.appliquer(load_cfg(), seulement=[x for x in a.module.split(',') if x] or None, retour=not a.sans_retour)
        for ok, t in res:
            print(('✓ ' if ok else '✗ ') + t)
        return 0 if all(ok for ok, _ in res) else 2
    if a.diagnostic:
        rub = None
        for r, st, t, d, c in checks.diagnostic(cfg):
            if r != rub:
                print('\n== %s' % r)
                rub = r
            print('  [%s] %s%s%s' % ({'ok': ' OK ', 'warn': 'ATTN', 'ko': 'ERR '}[st], t, (' — ' + d) if d else '', ('\n         → ' + c) if st != 'ok' and c else ''))
        return 0
    if a.reparer:
        for l in checks.reparer(cfg):
            print(l)
        return 0
    # Service web
    from . import server
    p = a.port or core.port(cfg, 'admin')
    if not a.no_tls and not os.path.exists(core.P(a.cert)):
        from . import certificats
        certificats.autosigne(cfg)
    server.demarrer(a.bind, p, core.P(a.cert), core.P(a.key), tls=not a.no_tls)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Invalide as ex:
        print('Erreur : %s' % ex)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
