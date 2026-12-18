# -*- coding: utf-8 -*-
"""Prépare le dossier telechargements/ : zips de moins de 25 Mo, script autonome de fabrication de l'ISO, SHA256SUMS.

    python3 docs/outils/paquets.py
"""
import base64, hashlib, io, os, re, tarfile, zipfile

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.abspath(os.path.join(ICI, '..', '..'))
TEL = os.path.join(RACINE, 'telechargements')
V = re.search(r"^VERSION = '(.+)'", open(os.path.join(RACINE, 'mcie-server', 'mcserver', 'core.py'), encoding='utf-8').read(), re.M).group(1)
EXEC = ('.sh',)


def ajouter(z, src, arc):
    """Ajoute un fichier ou un dossier (sans __pycache__), scripts .sh exécutables."""
    if os.path.isdir(src):
        for d, ds, fs in os.walk(src):
            ds[:] = [x for x in ds if x != '__pycache__']
            for f in sorted(fs):
                p = os.path.join(d, f)
                ajouter(z, p, os.path.join(arc, os.path.relpath(p, src)))
        return
    i = zipfile.ZipInfo(arc.replace(os.sep, '/'), date_time=(2026, 12, 18, 0, 0, 0))
    i.external_attr = (0o755 if arc.endswith(EXEC) else 0o644) << 16
    i.compress_type = zipfile.ZIP_DEFLATED
    z.writestr(i, open(src, 'rb').read())


def guides(z, arc):
    for f in sorted(os.listdir(os.path.join(RACINE, 'docs', 'pdf'))):
        ajouter(z, os.path.join(RACINE, 'docs', 'pdf', f), arc + '/' + f)


def main():
    os.makedirs(TEL, exist_ok=True)
    for f in os.listdir(TEL):
        os.remove(os.path.join(TEL, f))
    app = os.path.join(RACINE, 'mcie-server')
    # 1. application (+ guides PDF)
    n1 = 'mcie-server-%s-debian13.zip' % V
    with zipfile.ZipFile(os.path.join(TEL, n1), 'w') as z:
        ajouter(z, app, 'mcie-server-%s' % V)
        guides(z, 'mcie-server-%s/guides' % V)
    # 2. kit ISO autonome (application dans mcie/mcie-server-X.Y.Z)
    n2 = 'mcie-server-iso-kit-%s-debian13.zip' % V
    with zipfile.ZipFile(os.path.join(TEL, n2), 'w') as z:
        k = 'mcie-server-iso-kit-%s' % V
        ajouter(z, os.path.join(RACINE, 'iso'), k)
        ajouter(z, app, k + '/mcie/mcie-server-%s' % V)
        guides(z, k + '/guides')
    # 3. documentation
    n3 = 'mcie-server-%s-documentation-pdf-html.zip' % V
    with zipfile.ZipFile(os.path.join(TEL, n3), 'w') as z:
        for d in ('pdf', 'html', 'txt'):
            ajouter(z, os.path.join(RACINE, 'docs', d), 'mcie-server-%s-documentation/%s' % (V, d))
    # 4. script autonome : le kit ISO dans un seul fichier .sh
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as t:
        k = 'kit'
        t.add(os.path.join(RACINE, 'iso'), k, filter=lambda x: None if '__pycache__' in x.name else x)
        t.add(app, k + '/mcie/mcie-server-%s' % V, filter=lambda x: None if '__pycache__' in x.name else x)
        t.add(os.path.join(RACINE, 'docs', 'pdf'), k + '/guides')
    b64 = base64.encodebytes(buf.getvalue()).decode()
    sh = ('#!/bin/sh\n# fabriquer-iso-mcie-server.sh — fabrique l\'ISO MCIE Server %s sans cloner le dépôt (le kit est inclus dans ce fichier).\n'
          '# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server\n'
          '#   sudo apt-get install -y xorriso cpio gzip\n'
          '#   sh fabriquer-iso-mcie-server.sh [--bureau] debian-13.X.0-amd64-netinst.iso [sortie.iso]\n'
          'set -eu\nT=$(mktemp -d); trap \'rm -rf "$T"\' EXIT\n'
          'sed -n \'/^__KIT__$/,$p\' "$0" | tail -n +2 | base64 -d | tar -xzf - -C "$T"\n'
          'case "${1:-}" in --bureau) shift; B=--bureau ;; *) B="" ;; esac\n'
          'ORIG="$(cd "$(dirname "${1:-x}")" 2>/dev/null && pwd)/$(basename "${1:-x}")"\n'
          'SORTIE="${2:-}"\n'
          'if [ -n "$SORTIE" ]; then SORTIE="$(cd "$(dirname "$SORTIE")" && pwd)/$(basename "$SORTIE")"; fi\n'
          'sh "$T/kit/construire-iso.sh" $B "$ORIG" ${SORTIE:+"$SORTIE"}\n'
          'exit 0\n__KIT__\n') % V
    open(os.path.join(TEL, 'fabriquer-iso-mcie-server.sh'), 'w', newline='\n').write(sh + b64)
    os.chmod(os.path.join(TEL, 'fabriquer-iso-mcie-server.sh'), 0o755)
    open(os.path.join(TEL, 'LISEZ-MOI.md'), 'w', encoding='utf-8').write(
        '# Téléchargements MCIE Server %s\n\n| Fichier | Contenu |\n|---|---|\n'
        '| `%s` | application (portail, install.sh, outils, bureau) + guides PDF : `unzip` puis `sudo sh install.sh` |\n'
        '| `%s` | kit de fabrication de l\'ISO, application et guides compris |\n'
        '| `%s` | documentation complète : PDF, HTML, texte |\n'
        '| `fabriquer-iso-mcie-server.sh` | fabrique l\'ISO sans cloner le dépôt : `sh fabriquer-iso-mcie-server.sh debian-13.X.0-amd64-netinst.iso` |\n'
        '| `SHA256SUMS` | sommes de contrôle : `sha256sum -c SHA256SUMS` |\n\n'
        'Chaque fichier fait moins de 25 Mo. L\'ISO (environ 800 Mo) est publiée dans les Releases : '
        'https://github.com/mcie-project/mcie-server/releases\n' % (V, n1, n2, n3))
    with open(os.path.join(TEL, 'SHA256SUMS'), 'w') as f:
        for n in sorted(os.listdir(TEL)):
            if n not in ('SHA256SUMS', 'LISEZ-MOI.md'):
                f.write('%s  %s\n' % (hashlib.sha256(open(os.path.join(TEL, n), 'rb').read()).hexdigest(), n))
    for n in sorted(os.listdir(TEL)):
        print('%8.1f Mo  %s' % (os.path.getsize(os.path.join(TEL, n)) / 1e6, n))


if __name__ == '__main__':
    main()
