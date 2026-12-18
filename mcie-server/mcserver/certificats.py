# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCIE Server : certificats TLS (auto-signé, Let's Encrypt, import).

Un seul certificat pour tout le serveur : /etc/ssl/mcie-server/serveur.crt et .key
(portail d'administration, Apache par défaut, FTPS, XMPP…). Les sites web peuvent avoir leur propre
certificat Let's Encrypt (/etc/letsencrypt/live/NOM/).
"""
import os, re, tempfile

from .core import ACME_DIR, DRY, P, ROOT, Invalide, ecrire_atomique, run
from . import gen, systeme

CRT = '/etc/ssl/mcie-server/serveur.crt'
KEY = '/etc/ssl/mcie-server/serveur.key'
CROCHET = '/etc/letsencrypt/renewal-hooks/deploy/mcie-server'

SCRIPT_CROCHET = r'''#!/bin/sh
# MCIE Server : après chaque obtention ou renouvellement Let's Encrypt du nom du serveur,
# le certificat devient celui de tout le serveur (portail, Apache par défaut, FTPS, XMPP).
set -u
NOM=$(cat /etc/mcie-server/nom-certificat 2>/dev/null)
[ -n "$NOM" ] && [ "${RENEWED_LINEAGE:-}" = "/etc/letsencrypt/live/$NOM" ] || exit 0
install -d -m 755 /etc/ssl/mcie-server
install -m 644 "$RENEWED_LINEAGE/fullchain.pem" /etc/ssl/mcie-server/serveur.crt
install -m 600 "$RENEWED_LINEAGE/privkey.pem" /etc/ssl/mcie-server/serveur.key
systemctl restart mcie-server-admin 2>/dev/null
for s in apache2 vsftpd prosody; do systemctl is-active --quiet "$s" && systemctl reload-or-restart "$s"; done
[ -d /etc/prosody/certs ] && install -o root -g prosody -m 640 /etc/ssl/mcie-server/serveur.key /etc/prosody/certs/mcie.key \
	&& install -o root -g prosody -m 644 /etc/ssl/mcie-server/serveur.crt /etc/prosody/certs/mcie.crt
exit 0
'''


def infos(chemin=CRT):
    if not os.path.exists(P(chemin)):
        return None
    if DRY and ROOT:
        return {'sujet': 'CN=serveur.inframcie.fr', 'emetteur': "C=US, O=Let's Encrypt, CN=R11", 'fin': 'Mar 18 10:00:00 2027 GMT',
                'noms': 'DNS:serveur.inframcie.fr, DNS:serveur', 'jours': 90, 'autosigne': False}
    rc, out = run(['openssl', 'x509', '-in', P(chemin), '-noout', '-subject', '-issuer', '-enddate', '-ext', 'subjectAltName', '-checkend', '0'], ro=True)
    d = {'sujet': '', 'emetteur': '', 'fin': '', 'noms': ''}
    for l in out.splitlines():
        if l.startswith('subject='):
            d['sujet'] = l[8:].strip()
        elif l.startswith('issuer='):
            d['emetteur'] = l[7:].strip()
        elif l.startswith('notAfter='):
            d['fin'] = l[9:].strip()
        elif 'DNS:' in l or 'IP Address:' in l:
            d['noms'] = l.strip()
    import email.utils, time
    try:
        t = email.utils.parsedate_to_datetime(d['fin'].replace('GMT', '+0000')).timestamp()
        d['jours'] = int((t - time.time()) // 86400)
    except (TypeError, ValueError):
        d['jours'] = None
    d['autosigne'] = d['sujet'] == d['emetteur']
    return d


def autosigne(cfg, forcer=False):
    if os.path.exists(P(CRT)) and not forcer:
        return True, 'Certificat déjà présent.'
    nom = gen.fqdn(cfg)
    court = nom.split('.')[0]
    san = 'DNS:%s,DNS:%s,DNS:localhost,IP:127.0.0.1' % (nom, court)
    for i in systeme.interfaces_detectees():
        for a in i['adresses']:
            if ':' not in a:
                san += ',IP:' + a.split('/')[0]
    os.makedirs(P('/etc/ssl/mcie-server'), exist_ok=True)
    rc, out = run(['openssl', 'req', '-x509', '-newkey', 'rsa:3072', '-nodes', '-sha256', '-days', '825', '-subj', '/O=MCIE Server/CN=%s' % nom,
                   '-addext', 'subjectAltName=' + san, '-addext', 'extendedKeyUsage=serverAuth',
                   '-keyout', P(KEY), '-out', P(CRT)], timeout=60)
    if rc == 0 and not DRY:
        os.chmod(P(KEY), 0o600)
    return rc == 0, 'Certificat auto-signé créé pour %s.' % nom if rc == 0 else out[-300:]


def etapes_letsencrypt(cfg, noms, email):
    noms = [n for n in noms if n]
    if not noms:
        raise Invalide('Aucun nom pour le certificat.')
    for n in noms:
        if not re.match(r'^([a-z0-9-]+\.)+[a-z]{2,63}$', n):
            raise Invalide('Nom invalide pour Let\'s Encrypt : %s' % n)
    if not re.match(r'^[^@\s]+@[^@\s]+\.[a-z]{2,}$', email or '', re.I):
        raise Invalide('E-mail Let\'s Encrypt invalide (une adresse qui ne dépend pas de ce serveur).')
    serveur = gen.fqdn(cfg) in noms
    ecrire_atomique('/etc/mcie-server/nom-certificat', noms[0] + '\n', 0o644)
    ecrire_atomique(CROCHET, SCRIPT_CROCHET, 0o755)
    apache = os.path.exists(P('/usr/sbin/apache2')) and gen.actif(cfg, 'web')
    cmd = ['certbot', 'certonly', '-n', '--agree-tos', '--keep-until-expiring', '--expand', '-m', email, '--cert-name', noms[0]]
    cmd += ['--webroot', '-w', ACME_DIR] if apache else ['--standalone', '--preferred-challenges', 'http']
    for n in noms:
        cmd += ['-d', n]
    et = [('paquet certbot', ['sh', '-c', 'command -v certbot >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -q certbot'], None),
          ('dossier ACME', ['install', '-d', '-m', '755', ACME_DIR + '/.well-known/acme-challenge'], None),
          ('Let\'s Encrypt : %s' % ', '.join(noms), cmd, None)]
    if serveur:
        et.append(('certificat du serveur', ['env', 'RENEWED_LINEAGE=/etc/letsencrypt/live/%s' % noms[0], CROCHET], None))
    return et


def importer(crt_pem, key_pem):
    """Import d'un certificat (et de sa chaîne) avec sa clé privée ; vérifie qu'ils vont ensemble."""
    if b'BEGIN CERTIFICATE' not in crt_pem:
        raise Invalide('Le fichier certificat n\'est pas au format PEM (-----BEGIN CERTIFICATE-----).')
    if b'PRIVATE KEY' not in key_pem:
        raise Invalide('Le fichier clé n\'est pas une clé privée PEM (-----BEGIN PRIVATE KEY-----).')
    with tempfile.TemporaryDirectory() as t:
        c, k = os.path.join(t, 'c.pem'), os.path.join(t, 'k.pem')
        open(c, 'wb').write(crt_pem)
        open(k, 'wb').write(key_pem)
        os.chmod(k, 0o600)
        rc1, p1 = run(['openssl', 'x509', '-in', c, '-noout', '-pubkey'], ro=True)
        rc2, p2 = run(['openssl', 'pkey', '-in', k, '-pubout'], ro=True)
        if rc1 != 0 or rc2 != 0:
            raise Invalide('Certificat ou clé illisible : %s' % (p1 if rc1 else p2)[-200:])
        if p1.strip() != p2.strip():
            raise Invalide('La clé privée ne correspond pas au certificat.')
    ecrire_atomique(CRT, crt_pem, 0o644, brut=True)
    ecrire_atomique(KEY, key_pem, 0o600, brut=True)
    return 'Certificat importé ; il sert maintenant au portail et aux services.'


def lister_letsencrypt():
    base = P('/etc/letsencrypt/live')
    try:
        return sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)))
    except OSError:
        return []


