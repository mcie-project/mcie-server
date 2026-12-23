# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server 2 : serveurs web et Java, versions de PHP, MariaDB 10.11, phpMyAdmin et applications MCIE embarquées.

  - PHP : 8.4 vient de Debian 13 ; 7.4, 8.0 à 8.3 et 8.5 viennent du dépôt d'Ondřej Surý (packages.sury.org),
    ajouté seulement si l'une de ces versions est cochée, avec un fichier de priorités qui garde la 8.4 et les
    paquets « php-* » génériques de Debian. Chaque version a son PHP-FPM (/run/php/phpX.Y-fpm.sock).
  - Nginx et Tomcat : paquets Debian 13. Nginx cohabite avec Apache sur d'autres ports ; Tomcat écoute sur
    127.0.0.1 et Apache le publie en HTTPS (proxy inverse).
  - MariaDB 10.11 LTS : Debian 13 fournit la 11.8 ; la 10.11 tourne dans un conteneur Podman (image officielle
    docker.io/library/mariadb:10.11), mis à jour chaque nuit, sur le port 3307.
  - phpMyAdmin : paquet Debian 13, sans base de configuration (dbconfig-no-thanks), publié par Apache en HTTPS.
  - Applications MCIE : copiées avec MCIE Server dans /usr/share/mcie-server/applis-mcie et installées par
    leur propre install.sh (service systemd, HTTPS sur leur port) ; le mot de passe initial de l'administrateur
    est gardé dans /etc/mcie-server/apps/APPLI.env.
"""
import os, re, secrets

from . import modules as M
from .core import DRY, P, lire, run

APPLIS_MCIE_DIR = '/usr/share/mcie-server/applis-mcie'
ENV_DIR = '/etc/mcie-server/apps'
QUADLET = '/etc/containers/systemd'
SURY_CLE = '/usr/share/keyrings/debsuryorg-archive-keyring.gpg'
SURY_LISTE = '/etc/apt/sources.list.d/mcie-sury-php.sources'
SURY_PRIO = '/etc/apt/preferences.d/mcie-sury-php'
MARIADB10_IMAGE = 'docker.io/library/mariadb:10.11'
MARIADB10_DATA = '/var/lib/mcie-server/mariadb10'
# paquets génériques « php-* » de Debian (ils suivent la version par défaut de Debian, 8.4) : jamais pris chez Sury
PHP_GENERIQUES = ['php', 'php-cli', 'php-fpm', 'php-cgi', 'php-dev', 'php-mysql', 'php-pgsql', 'php-sqlite3', 'php-xml', 'php-mbstring',
                  'php-curl', 'php-gd', 'php-intl', 'php-zip', 'php-bcmath', 'php-json', 'php-ldap', 'php-soap', 'php-bz2', 'php-gmp',
                  'php-readline', 'php-tidy', 'php-imap', 'php-odbc', 'php-snmp', 'php-enchant', 'php-pspell', 'php-phpdbg',
                  'php-all-dev', 'libapache2-mod-php', 'libphp-embed']


def R(cfg, cle):
    return cfg['modules'][cle]['reglages']


def actif(cfg, cle):
    d = cfg['modules'].get(cle, {})
    return bool(d.get('actif') and d.get('installe'))


def lot(**kw):
    b = {'fichiers': [], 'pre': [], 'verifs': [], 'post': [], 'services': [], 'sensible': False, 'recharger': []}
    b.update(kw)
    return b


def secrets_fichier(nom, noms):
    """Lit /etc/mcie-server/apps/NOM.env et crée une fois les secrets manquants."""
    env = {}
    for l in lire(ENV_DIR + '/%s.env' % nom).splitlines():
        k, _, v = l.partition('=')
        if k and not k.startswith('#'):
            env[k.strip()] = v.strip()
    for n in noms:
        if not env.get(n):
            env[n] = secrets.token_urlsafe(18).replace('-', 'x').replace('_', 'y')
    return env


def fichier_env(nom, env, titre):
    return (ENV_DIR + '/%s.env' % nom, '# MCIE Server : secrets de %s (root seul)\n' % titre + ''.join('%s=%s\n' % kv for kv in sorted(env.items())), 0o600)


def ecrire_env(nom, env, titre):
    chemin, contenu, mode = fichier_env(nom, env, titre)
    from .core import ecrire_atomique
    os.makedirs(P(ENV_DIR), mode=0o700, exist_ok=True)
    ecrire_atomique(chemin, contenu.encode(), mode, brut=True)


# ================================================================== PHP
def versions(cfg):
    """Versions de PHP installées par le module PHP (la 8.4 de Debian si le module est absent)."""
    if cfg['modules'].get('php', {}).get('installe'):
        return M.versions_php(R(cfg, 'php')) or [M.PHP_DEBIAN]
    return [M.PHP_DEBIAN]


def version_defaut(cfg):
    v = versions(cfg)
    d = R(cfg, 'php').get('defaut') if cfg['modules'].get('php', {}).get('installe') else M.PHP_DEBIAN
    return d if d in v else v[-1] if M.PHP_DEBIAN not in v else M.PHP_DEBIAN


def socket_php(cfg, choix):
    """Socket PHP-FPM d'un site : '' = sans PHP, 'defaut' = version par défaut, 'X.Y' = cette version (si installée)."""
    if choix in ('', None, False):
        return None
    if choix is True or choix == 'defaut' or choix not in versions(cfg):
        choix = version_defaut(cfg)
    return '/run/php/php%s-fpm.sock' % choix


def besoin_sury(r):
    return any(v != M.PHP_DEBIAN for v in M.versions_php(r))


PRIORITES_SURY = '''# Généré par MCIE Server : le dépôt d'Ondřej Surý ne sert qu'aux versions de PHP absentes de Debian 13.
# PHP 8.4 et les paquets génériques « php-* » restent ceux de Debian (mises à jour de sécurité Debian).
Package: php8.4*
Pin: origin packages.sury.org
Pin-Priority: 100

Package: %s
Pin: origin packages.sury.org
Pin-Priority: 100
''' % ' '.join(PHP_GENERIQUES)


def gen_php(cfg):
    r = R(cfg, 'php')
    b = lot()
    vs = M.versions_php(r) or [M.PHP_DEBIAN]
    ini = ('; Généré par MCIE Server (module PHP) — réglages communs à toutes les versions\nmemory_limit = %s\nupload_max_filesize = %s\npost_max_size = %s\n'
           'max_execution_time = %d\ndate.timezone = %s\nexpose_php = Off\n') % (
        r.get('memoire') or '256M', r.get('envoi') or '64M', r.get('envoi') or '64M', int(r.get('duree') or 120),
        cfg['serveur'].get('fuseau') or 'Europe/Paris')
    for v in vs:
        for sapi in ('fpm', 'cli'):
            b['fichiers'].append(('/etc/php/%s/%s/conf.d/90-mcie.ini' % (v, sapi), ini, 0o644))
        b['verifs'].append(('php-fpm%s -t' % v, ['php-fpm%s' % v, '-t']))
        b['services'].append('php%s-fpm' % v)
    if besoin_sury(r):
        b['fichiers'].append((SURY_PRIO, PRIORITES_SURY, 0o644))
    d = version_defaut(cfg)
    b['post'].append(('commande « php » = PHP %s' % d, ['update-alternatives', '--set', 'php', '/usr/bin/php%s' % d], None, False))
    return b


def etapes_sury():
    """Étapes à faire AVANT apt-get update quand une version de PHP hors Debian est demandée : clé et dépôt Sury."""
    script = ('set -e; [ -s %(cle)s ] || { apt-get install -y -q --no-install-recommends curl ca-certificates; '
              'curl -fsSL -o /tmp/debsuryorg-archive-keyring.deb https://packages.sury.org/debsuryorg-archive-keyring.deb; '
              'dpkg -i /tmp/debsuryorg-archive-keyring.deb; rm -f /tmp/debsuryorg-archive-keyring.deb; }; '
              'cat > %(liste)s <<FIN\n# Ajouté par MCIE Server (module PHP) : versions de PHP absentes de Debian 13\nTypes: deb\n'
              'URIs: https://packages.sury.org/php/\nSuites: trixie\nComponents: main\nSigned-By: %(cle)s\nFIN') % {
        'cle': SURY_CLE, 'liste': SURY_LISTE}
    ecrire = ('mkdir -p /etc/apt/preferences.d; cat > %s <<\'FIN\'\n%sFIN' % (SURY_PRIO, PRIORITES_SURY))
    return [('priorités du dépôt Sury (PHP 8.4 reste celui de Debian)', ['sh', '-c', ecrire], None),
            ('dépôt PHP d\'Ondřej Surý (clé et source)', ['sh', '-c', script], {'DEBIAN_FRONTEND': 'noninteractive'})]


# ================================================================== Nginx
def require_nginx(cfg, acces, reseaux, v4, confiance):
    if acces == 'tous':
        return []
    nets = v4(reseaux(cfg, 'vert')) + (v4(reseaux(cfg, 'bleu')) if acces == 'vert+bleu' else []) + v4(confiance(cfg))
    return ['\t\tallow 127.0.0.1;'] + ['\t\tallow %s;' % n for n in dict.fromkeys(nets)] + ['\t\tdeny all;']


def ipv6():
    """IPv6 actif sur le serveur ? (sinon, « listen [::]:… » empêcherait Nginx de démarrer)"""
    return DRY or os.path.exists('/proc/net/if_inet6')


def ecoute(port, ssl=False, defaut=False):
    suite = (' ssl' if ssl else '') + (' default_server' if defaut else '') + ';'
    return ['\tlisten %d%s' % (port, suite)] + (['\tlisten [::]:%d%s' % (port, suite)] if ipv6() else [])


def gen_nginx(cfg, g):
    r = R(cfg, 'nginx')
    b = lot(services=['nginx'])
    ph, ps = int(r.get('port_http') or 8081), int(r.get('port_https') or 8444)
    crt0, key0, _ = g.certificat_pour(g.fqdn(cfg))
    o = [g.entete(cfg).rstrip(), '# Sites Nginx gérés par MCIE Server (module Nginx)', '',
         'client_max_body_size 256m;   # server_tokens off : déjà dans nginx.conf de Debian 13', '',
         'map $http_upgrade $mcie_connexion {', '\tdefault upgrade;', "\t''      close;", '}', '',
         'server {'] + ecoute(ph, defaut=True) + ecoute(ps, True, True) + [
         '\tssl_certificate %s;' % crt0, '\tssl_certificate_key %s;' % key0,
         '\troot /var/www/nginx/defaut;', '\tindex index.html;', '\tlocation /.well-known/acme-challenge/ { root %s; }' % g.ACME, '}', '']
    b['fichiers'].append(('/var/www/nginx/defaut/index.html', g.PAGE_WEB.replace('{{TITRE}}', g.fqdn(cfg) + ' (Nginx)'), 0o644))
    for s in g.L(cfg, 'nginx', 'sites'):
        noms = ' '.join([s['nom']] + g.separer(s.get('alias')))
        d = s.get('dossier') or '/var/www/nginx/%s' % s['nom']
        crt, key, _ = g.certificat_pour(s['nom'])
        acces = require_nginx(cfg, s.get('acces', 'tous'), g.reseaux, g.v4, g.confiance)
        corps = ['\tserver_name %s;' % noms, '\taccess_log /var/log/nginx/mcie-%s-acces.log;' % s['nom'],
                 '\terror_log /var/log/nginx/mcie-%s-erreurs.log;' % s['nom'],
                 '\tlocation /.well-known/acme-challenge/ { root %s; }' % g.ACME]
        if s.get('cible'):
            corps += ['\tlocation / {'] + acces + [
                '\t\tproxy_pass %s;' % s['cible'].rstrip('/'), '\t\tproxy_http_version 1.1;',
                '\t\tproxy_set_header Host $host;', '\t\tproxy_set_header X-Real-IP $remote_addr;',
                '\t\tproxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;', '\t\tproxy_set_header X-Forwarded-Proto $scheme;',
                '\t\tproxy_set_header Upgrade $http_upgrade;', '\t\tproxy_set_header Connection $mcie_connexion;',
                '\t\tproxy_read_timeout 3600s;', '\t}']
        else:
            sock = socket_php(cfg, s.get('php'))
            corps += ['\troot %s;' % d, '\tindex %s;' % ('index.php index.html' if sock else 'index.html index.htm'),
                      '\tlocation / {'] + acces + ['\t\ttry_files $uri $uri/ %s;' % ('/index.php?$args' if sock else '=404'), '\t}',
                                                   '\tlocation ~ /\\.(?!well-known) { deny all; }']
            if sock:
                corps += ['\tlocation ~ \\.php$ {'] + acces + ['\t\tinclude snippets/fastcgi-php.conf;   # try_files compris',
                                                               '\t\tfastcgi_pass unix:%s;' % sock, '\t}']
            b['post'].append(('dossier du site Nginx %s' % s['nom'], ['install', '-d', '-o', 'www-data', '-g', 'www-data', '-m', '2775', d], None, False))
            if not os.path.exists(P(d + '/index.html')) and not os.path.exists(P(d + '/index.php')):
                b['fichiers'].append((d + '/index.html', g.PAGE_WEB.replace('{{TITRE}}', s['nom']), 0o644))
        if s.get('https') and r.get('rediriger_https'):
            o += ['server {'] + ecoute(ph) + ['\tserver_name %s;' % noms,
                  '\tlocation /.well-known/acme-challenge/ { root %s; }' % g.ACME,
                  '\tlocation / { return 301 https://$host%s$request_uri; }' % ('' if ps == 443 else ':%d' % ps), '}']
        else:
            o += ['server {'] + ecoute(ph) + corps + ['}']
        if s.get('https'):
            o += ['server {'] + ecoute(ps, True) + ['\thttp2 on;',
                  '\tssl_certificate %s;' % crt, '\tssl_certificate_key %s;' % key] + corps + ['}']
        o.append('')
    b['fichiers'].append(('/etc/nginx/conf.d/mcie.conf', '\n'.join(o) + '\n', 0o644))
    b['pre'].append(('site Debian par défaut de Nginx', ['rm', '-f', '/etc/nginx/sites-enabled/default'], None, False))
    b['verifs'].append(('nginx -t', ['nginx', '-t', '-q']))
    return b


# ================================================================== Tomcat
SERVER_XML = '''<?xml version="1.0" encoding="UTF-8"?>
<!-- Généré par MCIE Server (module Tomcat) : connecteur HTTP sur 127.0.0.1, publié en HTTPS par Apache. -->
<Server port="-1" shutdown="SHUTDOWN">
  <Listener className="org.apache.catalina.startup.VersionLoggerListener" />
  <Listener className="org.apache.catalina.core.JreMemoryLeakPreventionListener" />
  <Listener className="org.apache.catalina.mbeans.GlobalResourcesLifecycleListener" />
  <Listener className="org.apache.catalina.core.ThreadLocalLeakPreventionListener" />
  <GlobalNamingResources>
    <Resource name="UserDatabase" auth="Container" type="org.apache.catalina.UserDatabase"
              description="Comptes du gestionnaire (tomcat-users.xml)"
              factory="org.apache.catalina.users.MemoryUserDatabaseFactory" pathname="conf/tomcat-users.xml" />
  </GlobalNamingResources>
  <Service name="Catalina">
    <Connector address="127.0.0.1" port="{PORT}" protocol="HTTP/1.1" connectionTimeout="20000"
               maxParameterCount="1000" URIEncoding="UTF-8" proxyName="{NOM}" proxyPort="443" scheme="https" secure="true" />
    <Engine name="Catalina" defaultHost="localhost">
      <Realm className="org.apache.catalina.realm.LockOutRealm">
        <Realm className="org.apache.catalina.realm.UserDatabaseRealm" resourceName="UserDatabase" />
      </Realm>
      <Host name="localhost" appBase="webapps" unpackWARs="true" autoDeploy="true">
        <Valve className="org.apache.catalina.valves.RemoteIpValve" internalProxies="127\\.0\\.0\\.1|::1" />
        <Valve className="org.apache.catalina.valves.AccessLogValve" directory="logs" prefix="localhost_access_log" suffix=".txt"
               pattern="%h %l %u %t &quot;%r&quot; %s %b" />
      </Host>
    </Engine>
  </Service>
</Server>
'''


def nom_tomcat(cfg):
    return (R(cfg, 'tomcat').get('nom') or '').strip().lower() or 'tomcat.%s' % (cfg['serveur'].get('domaine') or 'local')


def gen_tomcat(cfg, g):
    r = R(cfg, 'tomcat')
    v = r.get('version') or '10'
    svc = 'tomcat%s' % v
    b = lot(services=[svc])
    nom = nom_tomcat(cfg)
    port = int(r.get('port') or 8080)
    env = secrets_fichier('tomcat', ['TOMCAT_ADMIN_PASSWORD'])
    b['fichiers'].append(fichier_env('tomcat', env, 'Tomcat'))
    b['fichiers'].append(('/etc/%s/server.xml' % svc, SERVER_XML.replace('{PORT}', str(port)).replace('{NOM}', nom), 0o640))
    roles = 'manager-gui,admin-gui' if r.get('gestionnaire') else ''
    users = ('<?xml version="1.0" encoding="UTF-8"?>\n<!-- Généré par MCIE Server : compte du gestionnaire Tomcat (mot de passe dans le portail). -->\n'
             '<tomcat-users xmlns="http://tomcat.apache.org/xml" version="1.0">\n')
    if roles:
        users += '  <role rolename="manager-gui"/>\n  <role rolename="admin-gui"/>\n  <user username="admin" password="%s" roles="%s"/>\n' % (
            env['TOMCAT_ADMIN_PASSWORD'], roles)
    users += '</tomcat-users>\n'
    b['fichiers'].append(('/etc/%s/tomcat-users.xml' % svc, users, 0o640))
    b['fichiers'].append(('/etc/systemd/system/%s.service.d/mcie.conf' % svc,
                          '# Généré par MCIE Server (module Tomcat)\n[Service]\nEnvironment="JAVA_OPTS=-Djava.awt.headless=true -Xmx%dm -Dfile.encoding=UTF-8"\n'
                          % int(r.get('memoire') or 768), 0o644))
    b['pre'] += [('droits de server.xml', ['chgrp', 'tomcat', '/etc/%s/server.xml' % svc, '/etc/%s/tomcat-users.xml' % svc], None, False)]
    b['verifs'].append(('server.xml lisible', ['python3', '-c', 'import sys,xml.dom.minidom as d;[d.parse(f) for f in sys.argv[1:]]',
                                              P('/etc/%s/server.xml' % svc), P('/etc/%s/tomcat-users.xml' % svc)]))
    # publication HTTPS par Apache (module « Apache »)
    site = [g.entete(cfg).rstrip(), '# Tomcat publié par Apache (module Tomcat)', ''] + g.vhost_appli(cfg, nom, 'http://127.0.0.1:%d/' % port, r.get('acces', 'vert'))
    b['fichiers'].append(('/etc/apache2/sites-available/mcie-tomcat.conf', '\n'.join(site) + '\n', 0o644))
    b['pre'].append(('site Apache de Tomcat', ['a2ensite', '-q', 'mcie-tomcat'], None, False))
    b['verifs'].append(('apachectl configtest', ['apachectl', 'configtest']))
    b['recharger'].append('apache2')
    return b


# ================================================================== MariaDB 10.11 (conteneur)
SCRIPT_MARIADB10 = r'''#!/bin/sh
# Généré par MCIE Server : MariaDB 10.11 en conteneur (mcie-mariadb10-db)
#   sudo mcie-mariadb10 bases     crée ou met à jour les bases et comptes définis dans le portail
#   sudo mcie-mariadb10 console   ouvre la console SQL (root)
#   sudo mcie-mariadb10 maj       télécharge la dernière 10.11 et redémarre (sinon : chaque nuit)
set -u
. /etc/mcie-server/apps/mariadb10.env
C=mcie-mariadb10-db
attendre() { i=0; until podman exec "$C" mariadb-admin -uroot -p"$MARIADB_ROOT_PASSWORD" ping >/dev/null 2>&1; do
	i=$((i + 1)); [ $i -gt 90 ] && { echo "MariaDB 10.11 ne répond pas"; exit 1; }; sleep 2; done; }
case "${1:-}" in
bases) attendre; podman exec -i "$C" mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" < /etc/mcie-server/apps/mariadb10.sql && echo "bases à jour" ;;
console) attendre; exec podman exec -it "$C" mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" ;;
maj) podman pull docker.io/library/mariadb:10.11 && systemctl restart mcie-mariadb10-db ;;
*) sed -n '3,6p' "$0"; exit 1 ;;
esac
'''


def sql_ch(s):
    return (s or '').replace('\\', '\\\\').replace("'", "''")


def gen_mariadb10(cfg, g):
    from . import applis
    r = R(cfg, 'mariadb10')
    b = lot(services=['mcie-mariadb10-db'])
    env = secrets_fichier('mariadb10', ['MARIADB_ROOT_PASSWORD'])
    b['fichiers'].append(fichier_env('mariadb10', env, 'MariaDB 10.11'))
    port = int(r.get('port') or 3307)
    publie = '%s:%d:3306' % ('0.0.0.0' if r.get('reseau') else '127.0.0.1', port)
    b['fichiers'].append(applis.unite_conteneur('mcie-mariadb10-db', 'MariaDB 10.11 LTS', MARIADB10_IMAGE,
                                                env={'MARIADB_AUTO_UPGRADE': '1'}, env_fichier=ENV_DIR + '/mariadb10.env',
                                                volumes=['%s:/var/lib/mysql:Z' % MARIADB10_DATA], ports=[publie],
                                                exec_='--character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci'))
    hote = '%'   # sans « accès réseau », le port n'est publié que sur 127.0.0.1 : seul ce serveur (phpMyAdmin compris) s'y connecte
    sql = ['-- Généré par MCIE Server : bases et comptes de MariaDB 10.11']
    for x in g.L(cfg, 'mariadb10', 'bases'):
        u = x.get('utilisateur') or x['nom']
        sql += ["CREATE DATABASE IF NOT EXISTS `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;" % x['nom'],
                "CREATE USER IF NOT EXISTS '%s'@'%s' IDENTIFIED BY '%s';" % (u, hote, sql_ch(x.get('mdp'))),
                "ALTER USER '%s'@'%s' IDENTIFIED BY '%s';" % (u, hote, sql_ch(x.get('mdp'))),
                "GRANT ALL PRIVILEGES ON `%s`.* TO '%s'@'%s';" % (x['nom'], u, hote)]
    sql.append('FLUSH PRIVILEGES;')
    b['fichiers'].append((ENV_DIR + '/mariadb10.sql', '\n'.join(sql) + '\n', 0o600))
    b['fichiers'].append(('/usr/local/sbin/mcie-mariadb10', SCRIPT_MARIADB10, 0o755))
    b['fichiers'].append(('/usr/local/sbin/mcie-applis', applis.SCRIPT, 0o755))   # « sauver-bases » exporte aussi MariaDB 10.11
    b['pre'] = [('dossier des données', ['install', '-d', '-m', '750', MARIADB10_DATA], None, False),
                ('quadlet', ['systemctl', 'daemon-reload'], None, False),
                ('image MariaDB 10.11 (téléchargement)', ['podman', 'pull', '-q', MARIADB10_IMAGE], None, False)]
    b['verifs'].append(('sh -n mcie-mariadb10', ['sh', '-n', '/usr/local/sbin/mcie-mariadb10']))
    b['post'] += [('mises à jour automatiques des conteneurs', ['systemctl', 'enable', '--now', 'podman-auto-update.timer'], None, False),
                  ('bases et comptes (arrière-plan)', ['systemd-run', '--unit=mcie-mariadb10-bases', '--collect',
                                                       '/usr/local/sbin/mcie-mariadb10', 'bases'], None, False)]
    return b


# ================================================================== phpMyAdmin
def gen_phpmyadmin(cfg, g):
    r = R(cfg, 'phpmyadmin')
    b = lot()
    vs = versions(cfg)
    sock = '/run/php/php%s-fpm.sock' % (M.PHP_DEBIAN if M.PHP_DEBIAN in vs else version_defaut(cfg))
    serveurs = []
    bdd = cfg['modules'].get('bdd', {})
    if bdd.get('installe') and bdd.get('reglages', {}).get('mariadb', True):
        serveurs.append(('MariaDB 11.8 (Debian, ce serveur)', 'localhost', 0))
    if actif(cfg, 'mariadb10'):
        serveurs.append(('MariaDB 10.11 (conteneur)', '127.0.0.1', int(R(cfg, 'mariadb10').get('port') or 3307)))
    if not serveurs:
        serveurs.append(('MariaDB (ce serveur)', 'localhost', 0))
    php = ["<?php", "// Généré par MCIE Server (module phpMyAdmin) : serveurs MariaDB proposés à la connexion", "$i = 0;"]
    for lib, hote, port in serveurs:
        php += ["$i++;", "$cfg['Servers'][$i]['verbose'] = '%s';" % lib.replace("'", "\\'"), "$cfg['Servers'][$i]['auth_type'] = 'cookie';",
                "$cfg['Servers'][$i]['host'] = '%s';" % hote, "$cfg['Servers'][$i]['AllowNoPassword'] = false;"]
        if port:
            php += ["$cfg['Servers'][$i]['connect_type'] = 'tcp';", "$cfg['Servers'][$i]['port'] = '%d';" % port]
    php += ["$cfg['ServerDefault'] = 1;", "$cfg['DefaultLang'] = 'fr';", "$cfg['ForceSSL'] = true;", "$cfg['LoginCookieValidity'] = 3600;",
            "$cfg['VersionCheck'] = false;", "$cfg['TempDir'] = '/var/lib/phpmyadmin/tmp';", ""]
    b['fichiers'].append(('/etc/phpmyadmin/conf.d/mcie.php', '\n'.join(php), 0o644))
    conf = [g.entete(cfg).rstrip(), '# phpMyAdmin publié par Apache (module phpMyAdmin) : https://SERVEUR/phpmyadmin', '',
            'Alias /phpmyadmin /usr/share/phpmyadmin', '<Directory /usr/share/phpmyadmin>', '\tOptions SymLinksIfOwnerMatch', '\tDirectoryIndex index.php',
            '\t%s' % g.require(cfg, r.get('acces', 'vert')),
            '\t<FilesMatch "\\.php$">', '\t\tSetHandler "proxy:unix:%s|fcgi://localhost"' % sock, '\t</FilesMatch>',
            '\tRewriteEngine On', '\tRewriteCond %{HTTPS} !=on', '\tRewriteRule ^ https://%{HTTP_HOST}%{REQUEST_URI} [R=301,L]', '</Directory>']
    for d in ('templates', 'libraries', 'setup/lib', 'setup'):
        conf += ['<Directory /usr/share/phpmyadmin/%s>' % d, '\tRequire all denied', '</Directory>']
    b['fichiers'].append(('/etc/apache2/conf-available/mcie-phpmyadmin.conf', '\n'.join(conf) + '\n', 0o644))
    b['pre'] += [('dossier temporaire', ['install', '-d', '-o', 'www-data', '-g', 'www-data', '-m', '750', '/var/lib/phpmyadmin/tmp'], None, False),
                 ('configuration Debian de phpMyAdmin pour Apache', ['a2disconf', '-q', 'phpmyadmin'], None, False),
                 ('configuration MCIE de phpMyAdmin', ['a2enconf', '-q', 'mcie-phpmyadmin'], None, False)]
    b['verifs'].append(('php -l mcie.php', ['php', '-l', P('/etc/phpmyadmin/conf.d/mcie.php')]))
    b['verifs'].append(('apachectl configtest', ['apachectl', 'configtest']))
    b['recharger'].append('apache2')
    return b


PRESEED_PMA = ('phpmyadmin phpmyadmin/dbconfig-install boolean false\n'
               'phpmyadmin phpmyadmin/reconfigure-webserver multiselect\n')


# ================================================================== applications MCIE
def env_mcie(slug):
    return ENV_DIR + '/%s.env' % slug


def installee(slug):
    return os.path.exists(P('/etc/%s/app.json' % slug))


def gen_mcie(cle):
    def gen(cfg, g):
        # l'application gère elle-même sa configuration (/etc/APPLI) : MCIE Server ouvre ses ports et la démarre
        return lot(services=list(M.services(M.PAR_CLE[cle], R(cfg, cle))))
    return gen


def commande_mcie(cfg, cle, maj=False):
    m = M.PAR_CLE[cle]
    r = R(cfg, cle)
    src = '%s/%s/install.sh' % (APPLIS_MCIE_DIR, m['mcie'])
    cmd = ['bash', src, '-y', '--port', str(m['port_mcie'])]
    if not maj:
        cmd += ['--password-stdin', '--organisation', r.get('organisation') or cfg['serveur'].get('organisation') or 'MCIE']
    if cle == 'mcie_visio' and r.get('ip_publique'):
        cmd += ['--ip-publique', r['ip_publique']]
    return cmd


def etape_installer_mcie(cle):
    """Installe (ou met à jour, si elle est déjà là) une application MCIE depuis la copie embarquée."""
    m = M.PAR_CLE[cle]

    def faire():
        from .core import load_cfg
        cfg = load_cfg()
        slug = m['mcie']
        if not os.path.exists(P('%s/%s/install.sh' % (APPLIS_MCIE_DIR, slug))):
            raise RuntimeError('%s introuvable dans %s : relancez l\'installation de MCIE Server 2.' % (m['titre'], APPLIS_MCIE_DIR))
        if installee(slug):
            rc, out = run(commande_mcie(cfg, cle, maj=True), timeout=1800, env={'LC_ALL': 'C.UTF-8'})
            if rc:
                raise RuntimeError('mise à jour de %s en échec (code %s) : %s' % (m['titre'], rc, out[-800:]))
            return '%s déjà installée : mise à jour faite.' % m['titre']
        env = secrets_fichier(slug, ['ADMIN_PASSWORD'])
        env['ADMIN_LOGIN'] = 'admin'
        ecrire_env(slug, env, m['titre'])
        rc, out = run(commande_mcie(cfg, cle), inp=env['ADMIN_PASSWORD'] + '\n', timeout=1800, env={'LC_ALL': 'C.UTF-8'})
        if rc:
            raise RuntimeError('installation de %s en échec (code %s) : %s' % (m['titre'], rc, out[-800:]))
        return '%s installée : https://SERVEUR:%d (compte admin, mot de passe dans le portail).' % (m['titre'], m['port_mcie'])
    return ('installation de %s' % m['titre'], faire, None)


# ================================================================== étapes autour d'apt-get
def avant_apt(cfg, cles):
    """Étapes à faire avant apt-get update / install pour ces modules."""
    et = []
    if 'php' in cles and besoin_sury(R(cfg, 'php')):
        et += etapes_sury()
    if 'phpmyadmin' in cles:
        et.append(('réponses du paquet phpmyadmin (sans base de configuration)',
                   ['sh', '-c', 'printf "%s" | debconf-set-selections' % PRESEED_PMA.replace('\n', '\\n')], None))
    return et


def apres_apt(cfg, cles):
    """Étapes à faire après apt-get install (avant l'application de la configuration)."""
    return [etape_installer_mcie(c) for c in cles if c in M.MCIE_PAR_CLE]


def identifiants_mcie(cfg, cle):
    m = M.PAR_CLE[cle]
    env = secrets_fichier(m['mcie'], []) if os.path.exists(P(env_mcie(m['mcie']))) else {}
    return env.get('ADMIN_LOGIN', 'admin'), env.get('ADMIN_PASSWORD', '(créé à l\'installation)')
