#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# mcie-mise-a-jour : met à jour MCIE Server depuis GitHub (dépôt mcie-project/mcie-server).
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#   sudo mcie-mise-a-jour            vérifie, demande confirmation, installe
#   sudo mcie-mise-a-jour --oui      sans question (utilisé par le portail)
#   sudo mcie-mise-a-jour --verifier affiche seulement les versions
#   sudo mcie-mise-a-jour --depuis DOSSIER   installe le zip mcie-server-*-debian13.zip d'un dossier local
# Source : la dernière « Release » GitHub (mcie-server-X.Y.Z-debian13.zip + SHA256SUMS), sinon la branche main.
# La configuration (/etc/mcie-server) et les données ne sont jamais touchées ; une copie de l'ancienne version est gardée.
set -u
[ "$(id -u)" = 0 ] || { echo "Lancez en administrateur : sudo mcie-mise-a-jour"; exit 1; }
OUI=0; VERIF=0; DEPUIS=""
while [ $# -gt 0 ]; do
	case "$1" in --oui) OUI=1 ;; --verifier) VERIF=1 ;; --depuis) shift; DEPUIS="${1:-}" ;; *) echo "Option inconnue : $1"; exit 1 ;; esac
	shift
done
DEPOT=mcie-project/mcie-server
ACTUELLE=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" /opt/mcie-server/mcserver/core.py 2>/dev/null)
echo "Installé : MCIE Server ${ACTUELLE:-aucune}"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
if [ -n "$DEPUIS" ]; then
	cp "$DEPUIS"/mcie-server-*-debian13.zip "$TMP"/ || { echo "Aucun mcie-server-*-debian13.zip dans $DEPUIS"; exit 1; }
	cp "$DEPUIS"/SHA256SUMS "$TMP"/ 2>/dev/null
else
	API=$(curl -fsSL --max-time 30 "https://api.github.com/repos/$DEPOT/releases/latest") || { echo "GitHub injoignable."; exit 1; }
	URLS=$(printf '%s' "$API" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('tag_name','')); [print(a['browser_download_url']) for a in d.get('assets',[]) if a['name'].startswith('mcie-server-') and a['name'].endswith('-debian13.zip') or a['name']=='SHA256SUMS']")
	TAG=$(echo "$URLS" | head -n 1); DISPO=${TAG#v}
	echo "Dernière version publiée : ${DISPO:-inconnue}"
	[ "$VERIF" = 1 ] && exit 0
	if [ "$DISPO" = "$ACTUELLE" ] && [ "$OUI" = 0 ]; then echo "Déjà à jour."; exit 0; fi
	for u in $(echo "$URLS" | tail -n +2); do curl -fsSL --max-time 300 -o "$TMP/$(basename "$u")" "$u" || { echo "Téléchargement impossible : $u"; exit 1; }; done
fi
Z=$(ls "$TMP"/mcie-server-*-debian13.zip 2>/dev/null | head -n 1)
[ -n "$Z" ] || { echo "Archive introuvable."; exit 1; }
if [ -f "$TMP/SHA256SUMS" ]; then
	(cd "$TMP" && grep " $(basename "$Z")\$" SHA256SUMS | sha256sum -c -) || { echo "Somme de contrôle incorrecte : arrêt."; exit 1; }
fi
if [ "$OUI" = 0 ]; then printf "Installer %s ? [o/N] " "$(basename "$Z")"; read -r r; [ "$r" = o ] || [ "$r" = O ] || exit 0; fi
command -v unzip >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -q unzip
(cd "$TMP" && unzip -q "$Z")
D=$(ls -d "$TMP"/mcie-server-*/ | head -n 1)
sh "$D/install.sh" </dev/null
echo "Après : MCIE Server $(sed -n "s/^VERSION = '\(.*\)'/\1/p" /opt/mcie-server/mcserver/core.py)"
