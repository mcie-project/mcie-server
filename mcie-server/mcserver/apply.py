# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : application de la configuration.

Pour chaque lot (gen.py) : écriture atomique des fichiers -> commandes préalables -> vérification de syntaxe
-> en cas d'échec, retour immédiat à l'ancien contenu ; sinon commandes finales et redémarrage des services.

Réseau et pare-feu (« sensibles ») : l'ancien état est copié dans /var/lib/mcie-server/retour/ et un retour
arrière automatique est programmé (systemd-run, 180 s). L'administrateur confirme dans le portail
(« Garder ces réglages ») ; sans confirmation — par exemple parce qu'il a perdu l'accès — tout revient seul.
"""
import json, os, shutil, time

from . import gen, modules as M
from .core import APT_ENV, DATA_DIR, DRY, P, audit, expliquer, ecrire_atomique, load_cfg, run, save_cfg

RETOUR_DIR = DATA_DIR + '/retour'
DELAI_RETOUR = 180


def _lire_bin(p):
    try:
        with open(P(p), 'rb') as f:
            return f.read()
    except OSError:
        return None


def _restaurer(anciens):
    for chemin, (contenu, mode) in anciens.items():
        try:
            if contenu is None:
                if os.path.exists(P(chemin)):
                    os.remove(P(chemin))
            else:
                ecrire_atomique(chemin, contenu, mode, brut=True)
        except OSError:
            pass


def lots(cfg, seulement=None):
    """Lots à appliquer, dans l'ordre : système, réseau, modules actifs et installés, pare-feu."""
    out = []
    for cle in gen.ORDRE:
        if seulement and cle not in seulement:
            continue
        if cle == 'applis':
            if any(gen.actif(cfg, a) for a in gen.APPLIS_CLES) or os.path.exists(P('/etc/apache2/sites-available/mcie-applis.conf')):
                out.append((cle, gen.GENERATEURS[cle]))
            continue
        if cle not in ('systeme', 'reseau', 'parefeu') and not gen.actif(cfg, cle):
            continue
        if cle == 'parefeu' and not (cfg['modules']['parefeu'].get('installe') or DRY or cfg['modules']['parefeu'].get('actif')):
            continue
        out.append((cle, gen.GENERATEURS[cle]))
    return out


def programmer_retour(sauvegarde_dir):
    """Retour arrière automatique dans DELAI_RETOUR secondes (annulé par confirmer())."""
    run(['systemctl', 'stop', 'mcie-retour.timer'], timeout=15)
    rc, out = run(['systemd-run', '--unit=mcie-retour', '--on-active=%d' % DELAI_RETOUR, '--timer-property=AccuracySec=1s',
                   '/usr/local/sbin/mcie-server', '--retour-arriere', sauvegarde_dir], timeout=20)
    with open(DATA_DIR + '/retour-en-attente.json', 'w') as f:
        json.dump({'dossier': sauvegarde_dir, 'fin': time.time() + DELAI_RETOUR}, f)
    return rc == 0, out


def retour_en_attente():
    try:
        with open(DATA_DIR + '/retour-en-attente.json') as f:
            d = json.load(f)
        return d if d.get('fin', 0) > time.time() else None
    except (OSError, ValueError):
        return None


def confirmer():
    run(['systemctl', 'stop', 'mcie-retour.timer'], timeout=15)
    run(['systemctl', 'reset-failed', 'mcie-retour.service'], timeout=15)
    try:
        os.remove(DATA_DIR + '/retour-en-attente.json')
    except OSError:
        pass
    return True


def retour_arriere(dossier):
    """Restaure les fichiers copiés dans « dossier » et relance réseau et pare-feu (appelé par le minuteur)."""
    try:
        with open(os.path.join(dossier, 'index.json')) as f:
            idx = json.load(f)
    except (OSError, ValueError):
        return False, 'sauvegarde de retour introuvable : %s' % dossier
    for chemin, info in idx.items():
        if info['existe']:
            with open(os.path.join(dossier, info['nom']), 'rb') as f:
                ecrire_atomique(chemin, f.read(), info['mode'], brut=True)
        elif os.path.exists(P(chemin)):
            os.remove(P(chemin))
    if any(c.startswith('/etc/network/') for c in idx):
        run(['systemctl', 'restart', 'networking'], timeout=120)
    run(['nft', '-f', '/etc/nftables.conf'], timeout=60)
    try:
        os.remove(DATA_DIR + '/retour-en-attente.json')
    except OSError:
        pass
    audit('système', 'retour arrière automatique', dossier)
    return True, 'Configuration précédente restaurée (%d fichiers).' % len(idx)


def appliquer(cfg=None, seulement=None, retour=True, journal=None):
    """Applique la configuration. Renvoie [(ok, message)]."""
    cfg = cfg or load_cfg()
    res = []
    log = journal if journal is not None else []

    def note(ok, t):
        res.append((ok, t))
        log.append(('OK  ' if ok else 'ERR ') + t)
    sauvegarde_dir = None
    idx = {}
    for cle, fn in lots(cfg, seulement):
        titre = M.PAR_CLE[cle]['titre'] if cle in M.PAR_CLE else {'systeme': 'Système', 'reseau': 'Réseau', 'applis': 'Applications'}[cle]
        try:
            b = fn(cfg)
        except Exception as ex:  # noqa
            note(False, '%s : génération impossible — %s' % (titre, expliquer(ex)))
            continue
        if not (b['fichiers'] or b['pre'] or b['post'] or b['services'] or b['recharger']):
            continue
        anciens = {}
        for chemin, contenu, mode in b['fichiers']:
            if chemin not in anciens:
                anciens[chemin] = (_lire_bin(chemin), mode)
        # Réseau / pare-feu : copie de l'ancien état pour le retour arrière automatique
        if b['sensible'] and retour and not DRY:
            if sauvegarde_dir is None:
                sauvegarde_dir = os.path.join(RETOUR_DIR, time.strftime('%Y%m%d-%H%M%S'))
                os.makedirs(sauvegarde_dir, mode=0o700, exist_ok=True)
            for chemin, (contenu, mode) in anciens.items():
                if chemin not in idx:
                    nom = 'f%03d' % len(idx)
                    if contenu is not None:
                        with open(os.path.join(sauvegarde_dir, nom), 'wb') as f:
                            f.write(contenu)
                    idx[chemin] = {'nom': nom, 'existe': contenu is not None, 'mode': mode}
        change = False
        try:
            for chemin, contenu, mode in b['fichiers']:
                nouveau = contenu.encode() if isinstance(contenu, str) else contenu
                if anciens[chemin][0] != nouveau:
                    change = True
                ecrire_atomique(chemin, nouveau, mode, brut=True)
        except OSError as ex:
            _restaurer(anciens)
            note(False, '%s : écriture impossible — %s' % (titre, expliquer(ex)))
            continue
        echec = ''
        for lib, cmd, env, bloquant in b['pre']:
            rc, out = run(cmd, env=env, timeout=900)
            if rc != 0:
                log.append('    %s : code %s %s' % (lib, rc, out[-300:]))
                if bloquant:
                    echec = '%s (code %s) : %s' % (lib, rc, out[-400:])
                    break
        if not echec:
            for lib, cmd in b['verifs']:
                rc, out = run(cmd, timeout=300)
                if rc == 127:
                    log.append('    %s : commande absente (module non installé ?), vérification ignorée' % lib)
                    continue
                if rc != 0:
                    echec = '%s refusée : %s' % (lib, out[-600:])
                    break
        if echec:
            _restaurer(anciens)
            note(False, '%s : %s — ancienne configuration conservée.' % (titre, echec))
            continue
        avert = []
        for lib, cmd, env, bloquant in b['post']:
            rc, out = run(cmd, env=env, timeout=900)
            if rc != 0:
                avert.append('%s (code %s)' % (lib, rc))
                log.append('    %s : %s' % (lib, out[-300:]))
        if b['services']:
            run(['systemctl', 'daemon-reload'], timeout=60)
        quadlet = cle in ('applis', 'mariadb10')          # unités Quadlet : activées par leur section [Install]
        doux = quadlet or cle in M.MCIE_PAR_CLE          # pas de redémarrage sans changement (bases, applications MCIE)
        for s in b['services']:
            if not quadlet:
                run(['systemctl', 'enable', s], timeout=60)
            rc, out = run(['systemctl', 'restart' if (change or not doux) else 'start', s], timeout=600)
            if rc != 0:
                avert.append('service %s non démarré (code %s)' % (s, rc))
                log.append('    %s : %s' % (s, out[-300:]))
        for s in b['recharger']:
            run(['systemctl', 'reload-or-restart', s], timeout=120)
        note(not avert, '%s : %s%s' % (titre, 'appliqué' if change else 'à jour', (' — attention : ' + ', '.join(avert)) if avert else ''))
    # services des modules désactivés : arrêtés
    for m in M.CATALOGUE:
        if seulement and m['cle'] not in seulement:
            continue
        d = cfg['modules'][m['cle']]
        if d.get('installe') and not d.get('actif') and m['cle'] != 'parefeu':
            for s in M.services(m, d['reglages']):
                run(['systemctl', 'stop', s] if (m.get('app') or m.get('quadlet')) and s.startswith('mcie-') else ['systemctl', 'disable', '--now', s], timeout=120)
    if idx and sauvegarde_dir:
        with open(os.path.join(sauvegarde_dir, 'index.json'), 'w') as f:
            json.dump(idx, f)
        ok, out = programmer_retour(sauvegarde_dir)
        note(ok, ('Réseau / pare-feu modifiés : retour arrière automatique dans %d s sans confirmation.' % DELAI_RETOUR)
             if ok else 'Retour arrière automatique impossible à programmer : %s' % out)
    cfg = load_cfg()
    cfg['etat']['applique_le'] = time.strftime('%Y-%m-%d %H:%M:%S')
    cfg['etat']['modifie'] = False
    save_cfg(cfg)
    return res


# ------------------------------------------------------------------ installation et retrait des modules
def etapes_installation(cle, cfg):
    m = M.PAR_CLE[cle]
    r = cfg['modules'][cle]['reglages']
    deps = [d for d in m.get('requiert', []) if not cfg['modules'][d].get('installe')]
    paq = sorted(set(M.paquets(m, r)).union(*[M.paquets(M.PAR_CLE[d], cfg['modules'][d]['reglages']) for d in deps]))
    from . import serveurs
    et = serveurs.avant_apt(cfg, deps + [cle])
    if paq:
        et += [('apt-get update', ['apt-get', 'update', '-q'], APT_ENV),
               ('apt-get install %s' % ' '.join(paq), ['apt-get', 'install', '-y', '-q', '--no-install-recommends'] + paq, APT_ENV)]
    et += serveurs.apres_apt(cfg, deps + [cle])

    def marquer():
        c = load_cfg()
        for k in deps + [cle]:
            c['modules'][k]['installe'] = True
            c['modules'][k]['actif'] = True
        save_cfg(c)
        res = appliquer(c)
        return '\n'.join(('✓ ' if ok else '✗ ') + t for ok, t in res)
    et.append(('activation et application de « %s »' % m['titre'], marquer, None))
    return et


def etapes_retrait(cle, cfg, purger=False):
    m = M.PAR_CLE[cle]
    r = cfg['modules'][cle]['reglages']
    if m.get('app') or m.get('quadlet'):
        # unités générées par Quadlet : on les arrête, puis on retire leurs fichiers (les données restent dans /var/lib/mcie-server/apps)
        et = [('arrêt de %s' % s, ['systemctl', 'stop', s], None) for s in M.services(m, r) if s.startswith('mcie-')]

        def effacer():
            import glob
            for f in glob.glob(P('/etc/containers/systemd/mcie-%s*' % cle)) + glob.glob(P('/etc/containers/systemd/mcie-%s.*' % cle)):
                if os.path.exists(f):
                    os.remove(f)
            run(['systemctl', 'daemon-reload'], timeout=60)
            return 'unités de %s retirées (données conservées)' % m['titre']
        et.append(('retrait des unités de conteneurs', effacer, None))
    else:
        et = [('arrêt de %s' % s, ['systemctl', 'disable', '--now', s], None) for s in M.services(m, r)]

    def marquer():
        c = load_cfg()
        c['modules'][cle]['actif'] = False
        c['modules'][cle]['installe'] = False
        save_cfg(c)
        res = appliquer(c, seulement=['systeme', 'parefeu', 'fail2ban'] + (['applis'] if m.get('app') else [])
                        + (['phpmyadmin'] if cle == 'mariadb10' and c['modules']['phpmyadmin'].get('actif') else []))
        return '\n'.join(('✓ ' if ok else '✗ ') + t for ok, t in res)
    if purger and M.paquets(m, r):
        et.append(('apt-get remove', ['apt-get', 'remove', '-y', '-q'] + M.paquets(m, r), APT_ENV))
    et.append(('mise à jour du pare-feu', marquer, None))
    return et


def nettoyer_retours(garder=10):
    try:
        ds = sorted(os.listdir(RETOUR_DIR))
    except OSError:
        return
    for d in ds[:-garder]:
        shutil.rmtree(os.path.join(RETOUR_DIR, d), ignore_errors=True)
