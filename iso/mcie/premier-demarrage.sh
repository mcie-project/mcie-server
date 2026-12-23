#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server — installation au premier démarrage du serveur installé par l'ISO.
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
# Lance install.sh (non interactif) avec les réponses données pendant l'installation de Debian.
# En cas d'échec (réseau absent…), nouvel essai au démarrage suivant, 3 essais au maximum.
set -u

REP=/root/.mcie
LOG=/var/log/mcie-installation.log
MARQUE=/var/lib/mcie-server/.installe-par-iso
ESSAIS=/var/lib/mcie-installation.essais
ISSUE=/etc/issue.d/mcie-server.issue

exec >>"$LOG" 2>&1
umask 022
echo "===== $(date '+%F %T') : installation de MCIE Server"

n=$(cat "$ESSAIS" 2>/dev/null || echo 0); n=$((n + 1)); echo "$n" > "$ESSAIS"

# Attente du réseau et du DNS (jusqu'à 3 minutes)
i=0
until getent hosts deb.debian.org >/dev/null 2>&1 || [ $i -ge 90 ]; do sleep 2; i=$((i + 1)); done
getent hosts deb.debian.org >/dev/null 2>&1 || echo "Attention : deb.debian.org injoignable (réseau ou DNS)."

DOMAINE=$(cat "$REP/domaine" 2>/dev/null || true)
HOTE=$(cat "$REP/hostname" 2>/dev/null || true)
PROFIL=$(cat "$REP/profil" 2>/dev/null || echo fichiers)
EMAIL_LE=$(cat "$REP/email_le" 2>/dev/null || true)
APPLIS=$(tr -c 'a-z0-9_,' ',' < "$REP/applis" 2>/dev/null | sed 's/,,*/,/g; s/^,//; s/,$//' || true)
if [ -s "$REP/mdp" ]; then
	MCIESERVER_ADMIN_PASSWORD=$(cat "$REP/mdp")
	export MCIESERVER_ADMIN_PASSWORD
fi
[ "$PROFIL" = aucun ] && PROFIL=""

APP=$(ls -d /opt/mcie-installation/mcie-server-* | head -n 1)
cd "$APP" || exit 1

BUREAU=/opt/mcie-installation/bureau
# Variante bureau : certificat signé par une autorité locale (reconnue par Firefox), avant install.sh
[ -f "$BUREAU" ] && sh /opt/mcie-installation/bureau.sh certificat "$HOTE"

OK=0
sh ./install.sh ${DOMAINE:+--domaine "$DOMAINE"} ${HOTE:+--hostname "$HOTE"} ${PROFIL:+--profil "$PROFIL"} ${APPLIS:+--applis "$APPLIS"} </dev/null && OK=1
unset MCIESERVER_ADMIN_PASSWORD
if [ "$OK" = 1 ] && [ -n "$EMAIL_LE" ]; then
	python3 - "$EMAIL_LE" <<'PY'
import json, sys
p = '/etc/mcie-server/config.json'
c = json.load(open(p)); c['serveur']['email_le'] = sys.argv[1]
json.dump(c, open(p, 'w'), ensure_ascii=False, indent=1, sort_keys=True)
PY
fi
# SSH avec tous les droits (root compris) et serveur qui ne dort jamais
if [ "$OK" = 1 ]; then
	echo "== SSH et énergie"
	[ -x /usr/local/sbin/mcie-ssh ] && /usr/local/sbin/mcie-ssh </dev/null
	[ -x /usr/local/sbin/mcie-energie ] && /usr/local/sbin/mcie-energie </dev/null
	[ -x /usr/local/sbin/mcie-langue ] && /usr/local/sbin/mcie-langue </dev/null
fi
# Variante bureau : Firefox ouvre le portail à chaque ouverture de session, menu et fond d'écran
[ -f "$BUREAU" ] && sh /opt/mcie-installation/bureau.sh bureau

if [ "$OK" = 1 ] || [ "$n" -ge 3 ]; then
	if [ -f "$REP/mdp" ]; then dd if=/dev/zero of="$REP/mdp" bs=64 count=4 2>/dev/null; fi
	rm -rf "$REP"
	mkdir -p /var/lib/mcie-server
	date '+%F %T' > "$MARQUE"
	systemctl disable mcie-premier-demarrage.service >/dev/null 2>&1 || true
fi

if [ "$OK" = 1 ]; then
	PORT=$(mcie-server --ports 2>/dev/null | awk 'NR==1{print $1}'); PORT=${PORT:-10990}
	echo "===== Installation terminée."
	cat > "$ISSUE" <<EOF
MCIE Server est installé.
  Portail d'administration : https://\4:$PORT   (identifiant : admin ; mot de passe initial : admin)
  Le mot de passe initial « admin » doit être changé à la première connexion au portail.
  Depuis le navigateur d'un autre ordinateur du réseau ; rappel après connexion : mcie-portail
  Configuration en console : sudo mcie-config   |   modules : mcie-server --modules
  Diagnostic : sudo mcie-server --diagnostic   |   réparation : sudo mcie-reparer
  Guides : /usr/share/doc/mcie-server

EOF
else
	echo "===== Échec de l'essai $n (voir ci-dessus)."
	if [ "$n" -ge 3 ]; then
		printf 'MCIE Server : installation automatique en échec (journal : %s).\nÀ la main : cd %s && sudo sh install.sh\n\n' "$LOG" "$APP" > "$ISSUE"
	else
		printf 'MCIE Server : installation non terminée (essai %s/3), nouvel essai au prochain démarrage.\nJournal : %s\n\n' "$n" "$LOG" > "$ISSUE"
	fi
fi
exit 0
