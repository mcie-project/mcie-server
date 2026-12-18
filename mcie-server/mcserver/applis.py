# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : applications en conteneurs (GLPI, OCS Inventory, Zabbix, Kanboard, Nextcloud Hub).

Principe :
  - images OFFICIELLES des éditeurs, toujours la dernière version stable (étiquette « latest » ou dernière LTS) ;
  - Podman + Quadlet : chaque application est un « pod » systemd (application + sa base MariaDB dédiée
    + Redis / cron / Office pour Nextcloud), données dans /var/lib/mcie-server/apps/APPLI ;
  - publiée en HTTPS par Apache (module « Serveur web ») sous son propre nom : glpi.DOMAINE, cloud.DOMAINE… ;
  - mise à jour automatique chaque nuit (podman-auto-update.timer, AutoUpdate=registry) ;
  - mots de passe générés une fois, gardés dans /etc/mcie-server/apps/APPLI.env (root seul), affichés dans le portail.
"""
import os, secrets

from .core import P, lire

APPS_DIR = '/var/lib/mcie-server/apps'
ENV_DIR = '/etc/mcie-server/apps'
QUADLET = '/etc/containers/systemd'
MARIADB = 'docker.io/library/mariadb:lts'

# application -> port local (127.0.0.1) publié par le pod, nom DNS par défaut, identifiants initiaux
APPLIS = {
    'glpi': {'port': 10181, 'prefixe': 'glpi', 'titre': 'GLPI', 'login': ('glpi', 'glpi'),
             'aide': 'Comptes initiaux GLPI : glpi/glpi (super-admin), tech/tech, normal/normal, post-only/postonly — changez-les tous.'},
    'ocs': {'port': 10182, 'prefixe': 'ocs', 'titre': 'OCS Inventory', 'login': ('admin', 'admin'), 'chemin': '/ocsreports',
            'aide': 'Console : /ocsreports (admin / admin, à changer). Agents des postes : serveur https://NOM/ocsinventory'},
    'kanboard': {'port': 10183, 'prefixe': 'kanboard', 'titre': 'Kanboard', 'login': ('admin', 'admin'),
                 'aide': 'Compte initial : admin / admin — changez-le dans « Mon profil ».'},
    'nextcloud': {'port': 10184, 'prefixe': 'cloud', 'titre': 'Nextcloud', 'login': ('admin', None),
                  'aide': 'Compte administrateur créé à l\'installation (mot de passe ci-dessous). Applications mobiles et de bureau : adresse https://NOM'},
    'zabbix': {'port': 10186, 'prefixe': 'zabbix', 'titre': 'Zabbix', 'login': ('Admin', 'zabbix'),
               'aide': 'Compte initial : Admin / zabbix (A majuscule) — changez-le. Pour superviser ce serveur : hôte « Zabbix server », interface agent 10.88.0.1 port 10050.'},
}
PORT_OFFICE = 10185


def nom_appli(cfg, cle):
    r = cfg['modules'][cle]['reglages']
    dom = cfg['serveur'].get('domaine') or 'local'
    return (r.get('nom') or '').strip().lower() or '%s.%s' % (APPLIS[cle]['prefixe'], dom)


def nom_office(cfg):
    r = cfg['modules']['nextcloud']['reglages']
    return (r.get('nom_office') or '').strip().lower() or 'office.%s' % (cfg['serveur'].get('domaine') or 'local')


def secrets_appli(cle, noms):
    """Lit /etc/mcie-server/apps/CLE.env ; crée les mots de passe manquants (une seule fois)."""
    env = {}
    for l in lire(ENV_DIR + '/%s.env' % cle).splitlines():
        k, _, v = l.partition('=')
        if k and not k.startswith('#'):
            env[k.strip()] = v.strip()
    for n in noms:
        if not env.get(n):
            env[n] = secrets.token_urlsafe(18).replace('-', 'x').replace('_', 'y')
    return env


def fichier_env(cle, env):
    return (ENV_DIR + '/%s.env' % cle, '# MCIE Server : secrets de %s (root seul)\n' % cle + ''.join('%s=%s\n' % kv for kv in sorted(env.items())), 0o600)


def unite_pod(nom, desc, ports):
    return (QUADLET + '/%s.pod' % nom, '# Généré par MCIE Server\n[Unit]\nDescription=MCIE Server : %s\n\n[Pod]\nPodName=%s\n%s\n[Install]\nWantedBy=multi-user.target\n'
            % (desc, nom, ''.join('PublishPort=%s\n' % p for p in ports)), 0o644)


def unite_conteneur(nom, desc, image, pod=None, env=None, env_fichier=None, volumes=(), exec_=None, ports=(), extra=''):
    o = ['# Généré par MCIE Server', '[Unit]', 'Description=MCIE Server : %s' % desc, '', '[Container]', 'ContainerName=%s' % nom,
         'Image=%s' % image, 'AutoUpdate=registry']
    if pod:
        o.append('Pod=%s.pod' % pod)
    for k, v in (env or {}).items():
        v = '%s=%s' % (k, v)
        o.append('Environment=' + ('"%s"' % v if ' ' in v else v))
    if env_fichier:
        o.append('EnvironmentFile=%s' % env_fichier)
    for v in volumes:
        o.append('Volume=%s' % v)
    for p in ports:
        o.append('PublishPort=%s' % p)
    if exec_:
        o.append('Exec=%s' % exec_)
    if extra:
        o.append(extra)
    o += ['', '[Service]', 'Restart=always', 'TimeoutStartSec=900', '', '[Install]', 'WantedBy=multi-user.target', '']
    return (QUADLET + '/%s.container' % nom, '\n'.join(o), 0o644)


def base_mariadb(cle, env_fichier, utf8_bin=False):
    return unite_conteneur('mcie-%s-db' % cle, '%s (base de données)' % APPLIS[cle]['titre'], MARIADB, pod='mcie-%s' % cle,
                           env={'MARIADB_DATABASE': cle, 'MARIADB_USER': cle, 'MARIADB_AUTO_UPGRADE': '1'}, env_fichier=env_fichier,
                           volumes=['%s/%s/db:/var/lib/mysql:Z' % (APPS_DIR, cle)],
                           exec_='--character-set-server=utf8mb4 --collation-server=utf8mb4_bin' if utf8_bin else '--character-set-server=utf8mb4')


def definir(cfg, cle):
    """Fichiers (quadlets, secrets), dossiers et images d'une application. Renvoie (fichiers, dossiers, images, services)."""
    a = APPLIS[cle]
    ef = ENV_DIR + '/%s.env' % cle
    port = '127.0.0.1:%d:%d' % (a['port'], 8080 if cle == 'zabbix' else 80)
    fic, dos, img = [], ['%s/%s' % (APPS_DIR, cle)], []
    if cle == 'glpi':
        env = secrets_appli(cle, ['MARIADB_PASSWORD', 'MARIADB_ROOT_PASSWORD'])
        env['GLPI_DB_PASSWORD'] = env['MARIADB_PASSWORD']
        fic += [fichier_env(cle, env), unite_pod('mcie-glpi', 'GLPI', [port]), base_mariadb(cle, ef),
                unite_conteneur('mcie-glpi-app', 'GLPI', 'docker.io/glpi/glpi:latest', pod='mcie-glpi', env_fichier=ef,
                                env={'GLPI_DB_HOST': '127.0.0.1', 'GLPI_DB_PORT': '3306', 'GLPI_DB_NAME': 'glpi', 'GLPI_DB_USER': 'glpi',
                                     'TZ': cfg['serveur'].get('fuseau') or 'Europe/Paris'},
                                volumes=['%s/glpi/data:/var/glpi:Z' % APPS_DIR] )]
        dos += ['%s/glpi/db' % APPS_DIR, '%s/glpi/data' % APPS_DIR]
        img += ['docker.io/glpi/glpi:latest', MARIADB]
    elif cle == 'ocs':
        env = secrets_appli(cle, ['MARIADB_PASSWORD', 'MARIADB_ROOT_PASSWORD'])
        env['OCS_DB_PASS'] = env['MARIADB_PASSWORD']
        fic += [fichier_env(cle, env), unite_pod('mcie-ocs', 'OCS Inventory', [port]), base_mariadb(cle, ef),
                unite_conteneur('mcie-ocs-app', 'OCS Inventory', 'docker.io/ocsinventory/ocsinventory-docker-image:latest', pod='mcie-ocs',
                                env_fichier=ef, env={'OCS_DB_SERVER': '127.0.0.1', 'OCS_DB_PORT': '3306', 'OCS_DB_NAME': 'ocs', 'OCS_DB_USER': 'ocs',
                                                     'TZ': cfg['serveur'].get('fuseau') or 'Europe/Paris'},
                                volumes=['%s/ocs/reports:/var/lib/ocsinventory-reports:Z' % APPS_DIR, '%s/ocs/perl:/etc/ocsinventory-server:Z' % APPS_DIR,
                                         '%s/ocs/web:/usr/share/ocsinventory-reports/ocsreports/extensions:Z' % APPS_DIR])]
        dos += ['%s/ocs/%s' % (APPS_DIR, d) for d in ('db', 'reports', 'perl', 'web')]
        img += ['docker.io/ocsinventory/ocsinventory-docker-image:latest', MARIADB]
    elif cle == 'kanboard':
        fic += [unite_conteneur('mcie-kanboard', 'Kanboard', 'docker.io/kanboard/kanboard:latest', ports=[port],
                                volumes=['%s/kanboard/data:/var/www/app/data:Z' % APPS_DIR, '%s/kanboard/plugins:/var/www/app/plugins:Z' % APPS_DIR])]
        dos += ['%s/kanboard/data' % APPS_DIR, '%s/kanboard/plugins' % APPS_DIR]
        img += ['docker.io/kanboard/kanboard:latest']
    elif cle == 'zabbix':
        v = cfg['modules']['zabbix']['reglages'].get('version') or '8.0'
        env = secrets_appli(cle, ['MARIADB_PASSWORD', 'MARIADB_ROOT_PASSWORD'])
        env['MYSQL_PASSWORD'] = env['MARIADB_PASSWORD']
        commun = {'DB_SERVER_HOST': '127.0.0.1', 'MYSQL_DATABASE': 'zabbix', 'MYSQL_USER': 'zabbix'}
        srv = 'docker.io/zabbix/zabbix-server-mysql:alpine-%s-latest' % v
        web = 'docker.io/zabbix/zabbix-web-nginx-mysql:alpine-%s-latest' % v
        fic += [fichier_env(cle, env), unite_pod('mcie-zabbix', 'Zabbix', [port, '10051:10051']), base_mariadb(cle, ef, utf8_bin=True),
                unite_conteneur('mcie-zabbix-server', 'Zabbix (serveur)', srv, pod='mcie-zabbix', env_fichier=ef, env=commun),
                unite_conteneur('mcie-zabbix-web', 'Zabbix (interface web)', web, pod='mcie-zabbix', env_fichier=ef,
                                env=dict(commun, ZBX_SERVER_HOST='127.0.0.1', PHP_TZ=cfg['serveur'].get('fuseau') or 'Europe/Paris'))]
        fic.append(('/etc/zabbix/zabbix_agentd.conf.d/mcie.conf', '# Généré par MCIE Server : le serveur Zabbix (conteneur) interroge cet agent\n'
                    'Server=127.0.0.1,10.88.0.0/16\nServerActive=127.0.0.1\nHostname=%s\n' % (cfg['serveur'].get('hostname') or 'serveur'), 0o644))
        dos += ['%s/zabbix/db' % APPS_DIR]
        img += [srv, web, MARIADB]
    elif cle == 'nextcloud':
        r = cfg['modules']['nextcloud']['reglages']
        env = secrets_appli(cle, ['MARIADB_PASSWORD', 'MARIADB_ROOT_PASSWORD', 'NEXTCLOUD_ADMIN_PASSWORD', 'REDIS_HOST_PASSWORD'])
        env['MYSQL_PASSWORD'] = env['MARIADB_PASSWORD']
        nom = nom_appli(cfg, 'nextcloud')
        nc = {'MYSQL_HOST': '127.0.0.1', 'MYSQL_DATABASE': 'nextcloud', 'MYSQL_USER': 'nextcloud', 'NEXTCLOUD_ADMIN_USER': 'admin',
              'NEXTCLOUD_TRUSTED_DOMAINS': '%s localhost' % nom, 'REDIS_HOST': '127.0.0.1', 'OVERWRITEPROTOCOL': 'https',
              'OVERWRITECLIURL': 'https://%s' % nom, 'TRUSTED_PROXIES': '10.88.0.0/16 127.0.0.1', 'APACHE_DISABLE_REWRITE_IP': '1',
              'PHP_MEMORY_LIMIT': '1024M', 'PHP_UPLOAD_LIMIT': '16G', 'TZ': cfg['serveur'].get('fuseau') or 'Europe/Paris'}
        vol = ['%s/nextcloud/html:/var/www/html:Z' % APPS_DIR, '%s/nextcloud/data:/var/www/html/data:Z' % APPS_DIR]
        ports = [port] + (['127.0.0.1:%d:9980' % PORT_OFFICE] if r.get('office') else [])
        fic += [fichier_env(cle, env), unite_pod('mcie-nextcloud', 'Nextcloud Hub', ports), base_mariadb(cle, ef),
                unite_conteneur('mcie-nextcloud-redis', 'Nextcloud (cache Redis)', 'docker.io/library/redis:alpine', pod='mcie-nextcloud',
                                env_fichier=ef, exec_='sh -c "redis-server --requirepass $${REDIS_HOST_PASSWORD}"'),
                unite_conteneur('mcie-nextcloud-app', 'Nextcloud Hub', 'docker.io/library/nextcloud:apache', pod='mcie-nextcloud',
                                env_fichier=ef, env=nc, volumes=vol),
                unite_conteneur('mcie-nextcloud-cron', 'Nextcloud (tâches de fond)', 'docker.io/library/nextcloud:apache', pod='mcie-nextcloud',
                                env_fichier=ef, env=nc, volumes=vol, exec_='/cron.sh')]
        if r.get('office'):
            off = nom_office(cfg)
            fic.append(unite_conteneur('mcie-nextcloud-office', 'Nextcloud Office (Collabora)', 'docker.io/collabora/code:latest', pod='mcie-nextcloud',
                                       env={'aliasgroup1': 'https://%s:443' % nom, 'server_name': off,
                                            'extra_params': '--o:ssl.enable=false --o:ssl.termination=true', 'dictionaries': 'fr_FR en_US'},
                                       extra='AddCapability=MKNOD'))
            img.append('docker.io/collabora/code:latest')
        dos += ['%s/nextcloud/%s' % (APPS_DIR, d) for d in ('db', 'html', 'data')]
        img += ['docker.io/library/nextcloud:apache', 'docker.io/library/redis:alpine', MARIADB]
    return fic, dos, img, ['mcie-%s' % cle if cle == 'kanboard' else 'mcie-%s-pod' % cle]


SCRIPT = r'''#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server — applications en conteneurs (GLPI, OCS Inventory, Zabbix, Kanboard, Nextcloud Hub).
#   sudo mcie-applis etat                 conteneurs MCIE et leur état
#   sudo mcie-applis maj [APPLI]          télécharge la dernière version et redémarre (sinon : chaque nuit, automatiquement)
#   sudo mcie-applis finaliser nextcloud  réglages de Nextcloud après la première installation (lancé par le portail)
#   sudo mcie-applis sauver-bases         exporte les bases des applications dans /var/backups/mcie-bdd (lancé par mcie-sauvegarde)
set -u
case "${1:-}" in
etat) podman ps -a --filter name=mcie- --format 'table {{.Names}}\t{{.Status}}\t{{.Image}}' ;;
maj)
	if [ -n "${2:-}" ]; then
		for i in $(podman ps -a --filter "name=mcie-$2" --format '{{.Image}}' | sort -u); do podman pull "$i"; done
		for u in $(systemctl list-units --plain --no-legend "mcie-$2*" | awk '{print $1}'); do systemctl restart "$u"; done
	else
		podman auto-update
	fi ;;
finaliser)
	[ "${2:-}" = nextcloud ] || exit 1
	. /etc/mcie-server/apps/nextcloud.env
	OCC="podman exec -u www-data mcie-nextcloud-app php occ"
	i=0; until $OCC status 2>/dev/null | grep -q 'installed: true'; do i=$((i + 1)); [ $i -gt 120 ] && { echo "Nextcloud pas prêt"; exit 1; }; sleep 10; done
	$OCC config:system:set default_phone_region --value=FR
	$OCC config:system:set default_language --value=fr
	$OCC config:system:set default_locale --value=fr_FR
	$OCC config:system:set maintenance_window_start --type=integer --value=1
	$OCC config:system:set memcache.local --value='\OC\Memcache\APCu'
	$OCC config:system:set memcache.locking --value='\OC\Memcache\Redis'
	$OCC config:system:set memcache.distributed --value='\OC\Memcache\Redis'
	$OCC background:cron
	$OCC config:app:set files default_quota --value="${MCIE_QUOTA:-20 GB}"
	for a in ${MCIE_APPLIS:-}; do $OCC app:install "$a" || $OCC app:enable "$a"; done
	if [ -n "${MCIE_OFFICE:-}" ]; then
		$OCC app:install richdocuments || $OCC app:enable richdocuments
		$OCC config:app:set richdocuments wopi_url --value="https://$MCIE_OFFICE"
		$OCC config:app:set richdocuments public_wopi_url --value="https://$MCIE_OFFICE"
		$OCC richdocuments:activate-config || true
	fi
	$OCC db:add-missing-indices || true
	$OCC maintenance:repair --include-expensive || true
	echo "Nextcloud prêt." ;;
sauver-bases)
	mkdir -p /var/backups/mcie-bdd; chmod 700 /var/backups/mcie-bdd
	for f in /etc/mcie-server/apps/*.env; do
		[ -f "$f" ] || continue
		a=$(basename "$f" .env)
		podman container exists "mcie-$a-db" 2>/dev/null || continue
		R=$(sed -n 's/^MARIADB_ROOT_PASSWORD=//p' "$f")
		podman exec "mcie-$a-db" mariadb-dump -uroot -p"$R" --all-databases --single-transaction > "/var/backups/mcie-bdd/appli-$a.sql" \
			|| echo "export de la base de $a en échec"
	done ;;
*) sed -n '3,8p' "$0"; exit 1 ;;
esac
'''


def lot_applis(cfg, actif, lot, entete, vhost):
    """Lot commun à toutes les applications actives : quadlets, dossiers, images, publication Apache, script, mises à jour auto."""
    b = lot()
    b['fichiers'].append(('/usr/local/sbin/mcie-applis', SCRIPT, 0o755))
    b['verifs'].append(('sh -n mcie-applis', ['sh', '-n', '/usr/local/sbin/mcie-applis']))
    sites = [entete(cfg).rstrip(), '# Applications publiées par MCIE Server (proxy inverse vers les conteneurs)', '']
    actives = [c for c in APPLIS if actif(cfg, c)]
    for cle in actives:
        fic, dos, img, svcs = definir(cfg, cle)
        b['fichiers'] += fic
        for d in dos:
            b['pre'].append(('dossier %s' % d, ['install', '-d', '-m', '750', d], None, False))
        for i in img:
            b['pre'].append(('image %s (téléchargement)' % i.split('/')[-1], ['podman', 'pull', '-q', i], None, False))
        b['services'] += svcs
        r = cfg['modules'][cle]['reglages']
        nom = nom_appli(cfg, cle)
        sites += vhost(cfg, nom, 'http://127.0.0.1:%d/' % APPLIS[cle]['port'], r.get('acces', 'vert'),
                       nextcloud=(cle == 'nextcloud'), racine=APPLIS[cle].get('chemin'))
        if cle == 'nextcloud' and r.get('office'):
            sites += vhost(cfg, nom_office(cfg), 'http://127.0.0.1:%d/' % PORT_OFFICE, r.get('acces', 'tous'))
            b['post'].append(('réglages Nextcloud (arrière-plan)', ['systemd-run', '--unit=mcie-finaliser-nextcloud', '--collect',
                                                                     '--setenv=MCIE_OFFICE=%s' % nom_office(cfg), '--setenv=MCIE_QUOTA=%s' % (r.get('quota') or '20 GB'),
                                                                     '--setenv=MCIE_APPLIS=%s' % ' '.join(x.strip() for x in (r.get('applis') or '').replace(',', ' ').split()),
                                                                     '/usr/local/sbin/mcie-applis', 'finaliser', 'nextcloud'], None, False))
        elif cle == 'nextcloud':
            b['post'].append(('réglages Nextcloud (arrière-plan)', ['systemd-run', '--unit=mcie-finaliser-nextcloud', '--collect',
                                                                     '--setenv=MCIE_QUOTA=%s' % (r.get('quota') or '20 GB'),
                                                                     '--setenv=MCIE_APPLIS=%s' % ' '.join(x.strip() for x in (r.get('applis') or '').replace(',', ' ').split()),
                                                                     '/usr/local/sbin/mcie-applis', 'finaliser', 'nextcloud'], None, False))
        if cle == 'zabbix':
            b['services'].append('zabbix-agent')
            b['recharger'].append('zabbix-agent')
    b['fichiers'].append(('/etc/apache2/sites-available/mcie-applis.conf', '\n'.join(sites) + '\n', 0o644))
    b['pre'] = [('quadlets', ['systemctl', 'daemon-reload'], None, False)] + b['pre'] + [
        ('site Apache des applications', ['a2ensite', '-q', 'mcie-applis'], None, False)]
    b['verifs'].append(('apachectl configtest', ['apachectl', 'configtest']))
    b['post'] += [('mises à jour automatiques des conteneurs', ['systemctl', 'enable', '--now', 'podman-auto-update.timer'], None, False)]
    b['recharger'].append('apache2')
    return b


def identifiants(cfg, cle):
    """Ce que le portail affiche : adresse, compte initial, mots de passe générés."""
    a = APPLIS[cle]
    env = secrets_appli(cle, []) if os.path.exists(P(ENV_DIR + '/%s.env' % cle)) else {}
    url = 'https://%s%s' % (nom_appli(cfg, cle), a.get('chemin', ''))
    u, p = a['login']
    if cle == 'nextcloud':
        p = env.get('NEXTCLOUD_ADMIN_PASSWORD', '(créé à la première application)')
    return url, u, p, a['aide'].replace('NOM', nom_appli(cfg, cle)), env
