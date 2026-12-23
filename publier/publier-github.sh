#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# publier-github.sh — dépose le dépôt MCIE Server dans le profil GitHub mcie-project, AVEC GIT SEULEMENT
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#
# Windows : double-cliquez sur publier-github.bat (il lance ce script avec le « Git Bash » installé avec Git).
# Linux   : sh publier-github.sh MCIE-Server-X.Y.Z-Debian13-depot-github-final.zip
# Sans zip : le dossier « mcie-server » posé à côté de ce script (fichiers livrés un par un) est utilisé ;
#            son dossier « _github » est renommé « .github ».
#
#   sh publier-github.sh [ZIP]                  envoie le contenu du zip (+ le dossier telechargements/ voisin) dans un nouveau commit + étiquette vX.Y.Z
#   sh publier-github.sh [ZIP] --depot c/nom    autre dépôt que mcie-project/mcie-server
#   sh publier-github.sh [ZIP] --branche nom    autre branche que main
#
# Prérequis : Git (rien d'autre). Le dépôt doit exister sur GitHub : https://github.com/new
#   (propriétaire mcie-project, nom mcie-server, Public, SANS README ni licence).
# Identification : Windows ouvre la connexion GitHub dans le navigateur (Git Credential Manager) ;
# sous Linux, git demande l'utilisateur et un jeton (« Personal access token ») — le script ne stocke rien.
set -u

DEPOT=mcie-project/mcie-server; BRANCHE=main; ZIP=""
while [ $# -gt 0 ]; do
	case "$1" in
		--depot) shift; DEPOT="${1:-$DEPOT}" ;;
		--branche) shift; BRANCHE="${1:-main}" ;;
		-h|--help) sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
		*) ZIP="$1" ;;
	esac
	shift
done
URL=${MCIE_URL:-https://github.com/$DEPOT.git}
S0="$0"
# Windows : chemin « C:\…\publier-github.sh » converti pour Git Bash
case "$S0" in *\\*) command -v cygpath >/dev/null 2>&1 && S0=$(cygpath -u "$S0") || S0=$(printf '%s' "$S0" | tr '\\' '/') ;; esac
ICI=$(cd "$(dirname "$S0")" 2>/dev/null && pwd) || ICI=$(pwd)

stop() { echo; echo "ERREUR : $*"; echo; exit 1; }

# --- 0. la source : argument (zip ou dossier), sinon le dossier mcie-server voisin, sinon le zip le plus récent
# dossier du dépôt : « mcie-server » à côté du script ou du dossier courant, ou le dépôt qui contient ce script (publier/)
case "$ZIP" in *\\*) command -v cygpath >/dev/null 2>&1 && ZIP=$(cygpath -u "$ZIP") || ZIP=$(printf '%s' "$ZIP" | tr '\\' '/') ;; esac
est_depot() { [ -f "$1/README.md" ] && [ -d "$1/mcie-server/mcserver" ]; }
if [ -z "$ZIP" ]; then
	for c in "$ICI/mcie-server" "$(pwd)/mcie-server" "$ICI/.." "$ICI/../mcie-server" "$(pwd)"; do
		if est_depot "$c"; then ZIP=$(cd "$c" && pwd); break; fi
	done
fi
if [ -z "$ZIP" ]; then
	ZIP=$(ls -t "$ICI"/MCIE-Server-*-depot-github-final.zip ./MCIE-Server-*-depot-github-final.zip 2>/dev/null | head -n 1)
fi
[ -n "$ZIP" ] && [ -e "$ZIP" ] || stop "dépôt introuvable (cherché dans : $ICI et $(pwd)).
   Mettez ce script à côté du dossier « mcie-server » (ou du zip MCIE-Server-X.Y.Z-Debian13-depot-github-final.zip),
   ou glissez le dossier mcie-server sur publier-github.bat."
command -v git >/dev/null 2>&1 || stop "git n'est pas installé (Windows : https://git-scm.com/download/win ; Debian : sudo apt install git)."
echo "== MCIE Server : publication sur GitHub ($DEPOT, branche $BRANCHE)"
echo "   Source : $ZIP"

TRAVAIL=$(mktemp -d 2>/dev/null || echo "${TMPDIR:-/tmp}/mcie-publier-$$")
mkdir -p "$TRAVAIL/zip"
trap 'rm -rf "$TRAVAIL"' EXIT

# --- 1. décompression (unzip, sinon tar de Windows 10/11, sinon PowerShell)
echo "== 1. Décompression"
if [ -d "$ZIP" ]; then
	cp -R "$ZIP" "$TRAVAIL/zip/mcie-server" || stop "copie du dossier impossible."
	[ -d "$TRAVAIL/zip/mcie-server/_github" ] && [ ! -e "$TRAVAIL/zip/mcie-server/.github" ] && mv "$TRAVAIL/zip/mcie-server/_github" "$TRAVAIL/zip/mcie-server/.github"
	echo "   dossier mcie-server utilisé (sans zip)"
elif command -v unzip >/dev/null 2>&1; then
	unzip -q "$ZIP" -d "$TRAVAIL/zip" || stop "décompression impossible."
elif [ -x /c/Windows/System32/tar.exe ]; then
	( cd "$TRAVAIL/zip" && /c/Windows/System32/tar.exe -xf "$(cygpath -w "$ZIP" 2>/dev/null || echo "$ZIP")" ) || stop "décompression impossible (tar)."
elif command -v powershell.exe >/dev/null 2>&1; then
	powershell.exe -NoProfile -Command "Expand-Archive -LiteralPath '$(cygpath -w "$ZIP")' -DestinationPath '$(cygpath -w "$TRAVAIL/zip")' -Force" || stop "décompression impossible (PowerShell)."
else
	stop "aucun outil pour décompresser (installez unzip)."
fi
SRC="$TRAVAIL/zip/mcie-server"
[ -d "$SRC/_github" ] && [ ! -e "$SRC/.github" ] && mv "$SRC/_github" "$SRC/.github"
[ -d "$SRC" ] || SRC=$(find "$TRAVAIL/zip" -mindepth 1 -maxdepth 1 -type d | head -n 1)
[ -f "$SRC/README.md" ] || stop "le zip ne contient pas le dépôt MCIE Server (README.md absent)."
VERSION=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" "$SRC/mcie-server/mcserver/core.py" 2>/dev/null | head -n 1)
[ -n "$VERSION" ] || VERSION=$(basename "$ZIP" | sed -n 's/^MCIE-Server-\([0-9.]*\)-.*/\1/p')
TAG=v$VERSION
echo "   MCIE Server $VERSION pour Debian 13 (étiquette $TAG)"

# --- 2. le dépôt GitHub existe-t-il ? (la connexion GitHub peut s'ouvrir ici)
echo "== 2. Accès au dépôt $URL"
git ls-remote "$URL" >"$TRAVAIL/ls.txt" 2>"$TRAVAIL/ls.err"
if [ $? -ne 0 ]; then
	cat "$TRAVAIL/ls.err"
	stop "dépôt inaccessible. Vérifiez qu'il existe : https://github.com/$DEPOT
   (sinon créez-le sur https://github.com/new : propriétaire ${DEPOT%%/*}, nom ${DEPOT#*/}, Public, sans README)
   et que vous êtes connecté avec le compte ${DEPOT%%/*}."
fi

# --- 3. copie de travail : clone léger si le dépôt a déjà des commits, sinon dépôt neuf
echo "== 3. Préparation"
if grep -q "refs/heads/$BRANCHE\$" "$TRAVAIL/ls.txt"; then
	git clone -q --depth 1 --branch "$BRANCHE" "$URL" "$TRAVAIL/depot" || stop "clonage impossible."
	echo "   dépôt existant : l'historique est conservé"
else
	mkdir -p "$TRAVAIL/depot"
	git -C "$TRAVAIL/depot" init -q
	git -C "$TRAVAIL/depot" checkout -q -b "$BRANCHE"
	git -C "$TRAVAIL/depot" remote add origin "$URL"
	echo "   dépôt vide : premier envoi"
fi
cd "$TRAVAIL/depot" || exit 1
git config core.autocrlf false          # garder les fins de ligne Linux des scripts .sh
git config core.longpaths true
git config core.quotepath false
git config push.negotiate false
git config http.postBuffer 524288000    # gros envoi (≈ 30 Mo) sans « RPC failed »
git config user.name >/dev/null 2>&1 || git config user.name "${DEPOT%%/*}"
git config user.email >/dev/null 2>&1 || git config user.email "${DEPOT%%/*}@users.noreply.github.com"

# --- 4. remplacement des fichiers par ceux du zip
echo "== 4. Mise à jour des fichiers"
find . -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
cp -R "$SRC"/. . || stop "copie des fichiers impossible."
# Fichiers de téléchargement livrés à part (chacun < 25 Mo) : dossier « telechargements » à côté du zip
TEL="$(cd "$(dirname "$ZIP")" && pwd)/telechargements"
if [ -d "$TEL" ]; then
	mkdir -p telechargements
	cp -R "$TEL"/. telechargements/ && echo "   dossier telechargements/ ajouté ($(ls "$TEL" | wc -l) fichiers)"
fi
# GitHub refuse les fichiers de plus de 100 Mo
find . -path ./.git -prune -o -type f -size +95M -print | while read -r f; do
	echo "   trop gros pour GitHub (> 95 Mo), non envoyé : $f"; rm -f "$f"
done
git add -A
if git diff --cached --quiet 2>/dev/null; then
	echo "   aucun changement par rapport à GitHub."
else
	git commit -q -m "MCIE Server $VERSION pour Debian 13" || stop "commit impossible."
	echo "   commit : $(git log -1 --format='%h %s')"
fi
git tag -f "$TAG" >/dev/null

# --- 5. envoi
echo "== 5. Envoi vers GitHub (peut prendre plusieurs minutes : ≈ 30 Mo)"
git push -u origin "$BRANCHE" || stop "envoi refusé : vérifiez l'identification (compte ${DEPOT%%/*}) et vos droits sur $DEPOT."
git push -f origin "refs/tags/$TAG" && echo "   étiquette $TAG envoyée : Release créée et construction de l'ISO lancée" || stop "étiquette $TAG refusée : sans elle, pas de Release ni d'ISO (voir le message ci-dessus)."

echo
echo "Terminé : https://github.com/$DEPOT"
echo "Release (facultatif, pour l'ISO et la page de téléchargement) :"
echo "   https://github.com/$DEPOT/releases/new?tag=$TAG  — titre « MCIE Server $VERSION pour Debian 13 »,"
echo "   fichiers : le dossier telechargements/ (et l ISO) — ou laissez GitHub Actions les joindre."
echo "Les serveurs voient la nouvelle version tout de suite : sudo mcie-mise-a-jour --verifier"
echo "   (sans Release, ils prennent les fichiers du dossier telechargements/ de la branche $BRANCHE)."
