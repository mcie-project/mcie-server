#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server : installation OU mise à jour sur Debian 13 « trixie », en root.
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#   sudo sh install.sh                      installe, ou met à jour la version déjà présente (toujours)
#   sudo sh install.sh --minimal            portail seul, aucun module activé
#   sudo sh install.sh --profil fichiers    installe aussi un profil (fichiers, passerelle, ad, web, webcomplet, complet, mcie, applis)
#   sudo sh install.sh --applis mcie_itsm,mcie_cloud,nginx,tomcat     ajoute des applications ou des serveurs (voir le Centre logiciel)
#        applications MCIE : mcie_itsm mcie_supervision mcie_kanban mcie_visio mcie_cloud (fournies avec MCIE Server)
#        serveurs : php nginx tomcat mariadb10 phpmyadmin ; autres éditeurs (conteneurs) : glpi ocs zabbix kanboard nextcloud
#   sudo sh install.sh --hostname serveur.inframcie.fr --domaine inframcie.fr
# Variable facultative : MCIESERVER_ADMIN_PASSWORD (mot de passe de « admin » à la première installation).
# Sans elle : identifiant « admin », mot de passe initial « admin », à changer obligatoirement à la première connexion.
set -eu

DEST=/opt/mcie-server
CONF=/etc/mcie-server
DATA=/var/lib/mcie-server
MINIMAL=0
PROFIL=""
APPLIS=""
DOMAINE=""
HOTE=""
while [ $# -gt 0 ]; do
	case "$1" in
		--minimal) MINIMAL=1 ;;
		--profil) shift; PROFIL="${1:-}" ;;
		--applis) shift; APPLIS="${1:-}" ;;
		--domaine) shift; DOMAINE="${1:-}" ;;
		--hostname) shift; HOTE="${1:-}" ;;
		-h|--help) sed -n '2,10p' "$0"; exit 0 ;;
		*) echo "Option inconnue : $1"; exit 1 ;;
	esac
	shift
done

[ "$(id -u)" = 0 ] || { echo "Lancez ce script en root (sudo sh install.sh)."; exit 1; }

. /etc/os-release
if [ "${VERSION_ID:-}" != "13" ]; then
	echo "Attention : ce système est « ${PRETTY_NAME:-inconnu} ». MCIE Server est conçu pour Debian 13 « trixie »."
	if [ -t 0 ]; then
		printf "Continuer quand même ? [o/N] "; read -r r || r=""
		[ "$r" = o ] || [ "$r" = O ] || exit 1
	elif [ "${MCIESERVER_FORCER:-0}" != 1 ]; then
		echo "Arrêt (MCIESERVER_FORCER=1 pour forcer)."; exit 1
	fi
fi
ARCH=$(dpkg --print-architecture 2>/dev/null || uname -m)
case "$ARCH" in amd64|arm64) ;; *) echo "Attention : architecture $ARCH non testée (prévu : amd64, arm64)." ;; esac
RAM_MO=$(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo 2>/dev/null || echo 0)
[ "${RAM_MO:-0}" -ge 1800 ] || echo "Attention : ${RAM_MO} Mo de mémoire — 2 Go minimum, 4 Go avec l'antivirus ou l'IPS."

SRC="$(cd "$(dirname "$0")" && pwd)"
[ -f "$SRC/mcserver/core.py" ] || { echo "Dossier mcserver introuvable à côté de install.sh."; exit 1; }
NOUVELLE=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" "$SRC/mcserver/core.py")
ANCIENNE=""
[ -f "$DEST/mcserver/core.py" ] && ANCIENNE=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" "$DEST/mcserver/core.py")
if [ -n "$ANCIENNE" ]; then echo "== Mise à jour de MCIE Server $ANCIENNE -> $NOUVELLE"; else echo "== Installation de MCIE Server $NOUVELLE"; fi

echo "== Paquets de base"
apt-get update -q || echo "ATTENTION : apt-get update a échoué (on continue)."
DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends python3 openssl ca-certificates iproute2 bind9-dnsutils \
	ldap-utils curl qrencode nftables sudo \
	|| echo "ATTENTION : installation de paquets incomplète (on continue)."
command -v python3 >/dev/null || { echo "python3 absent : apt-get install python3, puis relancez."; exit 1; }

mkdir -p "$DEST" "$CONF" "$DATA" "$DATA/acme/.well-known/acme-challenge" /etc/ssl/mcie-server
chmod 700 "$CONF"
chmod 711 "$DATA"
chmod 755 "$DATA/acme" "$DATA/acme/.well-known" "$DATA/acme/.well-known/acme-challenge"

if [ -n "$ANCIENNE" ]; then
	systemctl stop mcie-server-admin 2>/dev/null || true
	SAUV="$DATA/avant-maj-$ANCIENNE-$(date +%Y%m%d-%H%M%S).tar.gz"
	tar -czf "$SAUV" -C / "${DEST#/}/mcserver" "${CONF#/}" 2>/dev/null || true
	chmod 600 "$SAUV" 2>/dev/null || true
	echo "Ancienne version et configuration sauvegardées : $SAUV"
fi

# Code (remplace toujours l'ancienne version)
rm -rf "$DEST/mcserver.new"
cp -r "$SRC/mcserver" "$DEST/mcserver.new"
find "$DEST/mcserver.new" -name __pycache__ -type d -prune -exec rm -rf {} +
rm -rf "$DEST/mcserver"
mv "$DEST/mcserver.new" "$DEST/mcserver"
chmod -R u=rwX,go=rX "$DEST"
printf '#!/bin/sh\nPYTHONPATH=%s exec /usr/bin/python3 -m mcserver "$@"\n' "$DEST" > /usr/local/sbin/mcie-server
chmod 755 /usr/local/sbin/mcie-server
ln -sf /usr/local/sbin/mcie-server /usr/local/bin/mcie-server
MC=/usr/local/sbin/mcie-server
printf '#!/bin/sh\nexec /usr/local/sbin/mcie-server --assistant "$@"\n' > /usr/local/sbin/mcie-config
chmod 755 /usr/local/sbin/mcie-config

# Outils d'exploitation
for f in "$SRC"/systeme/*.sh; do
	[ -f "$f" ] || continue
	n=$(basename "$f" .sh)
	install -m 755 "$f" "/usr/local/sbin/$n"
done
[ -f /usr/local/sbin/mcie-portail ] && ln -sf /usr/local/sbin/mcie-portail /usr/local/bin/mcie-portail
mkdir -p /etc/update-motd.d
printf '#!/bin/sh\n[ -x /usr/local/sbin/mcie-portail ] && /usr/local/sbin/mcie-portail\n' > /etc/update-motd.d/60-mcie-server
chmod 755 /etc/update-motd.d/60-mcie-server

# Guides (portail › Aide › Documentation)
if [ -d "$SRC/guides" ]; then
	mkdir -p /usr/share/doc/mcie-server
	cp -r "$SRC/guides/." /usr/share/doc/mcie-server/
fi
# Applications MCIE fournies avec MCIE Server (installées depuis le Centre logiciel) ; celles déjà installées sont mises à jour
if [ -d "$SRC/applis-mcie" ]; then
	rm -rf /usr/share/mcie-server/applis-mcie.new
	mkdir -p /usr/share/mcie-server
	cp -r "$SRC/applis-mcie" /usr/share/mcie-server/applis-mcie.new
	rm -rf /usr/share/mcie-server/applis-mcie
	mv /usr/share/mcie-server/applis-mcie.new /usr/share/mcie-server/applis-mcie
	for a in /usr/share/mcie-server/applis-mcie/*/; do
		n=$(basename "$a")
		[ -f "/etc/$n/app.json" ] || continue
		echo "== mise à jour de $n"
		bash "$a/install.sh" -y >/var/log/mcie-server-maj-$n.log 2>&1 || echo "ATTENTION : mise à jour de $n en échec (/var/log/mcie-server-maj-$n.log)."
	done
fi
# Bureau graphique : menu Applications › MCIE Server, icônes, fond d'écran (« sudo mcie-bureau »)
if [ -f "$SRC/bureau/mcie-bureau.sh" ]; then
	rm -rf /usr/local/share/mcie-server/bureau
	mkdir -p /usr/local/share/mcie-server
	cp -r "$SRC/bureau" /usr/local/share/mcie-server/bureau
	printf '#!/bin/sh\nexec /bin/sh /usr/local/share/mcie-server/bureau/mcie-bureau.sh "$@"\n' > /usr/local/sbin/mcie-bureau
	chmod 755 /usr/local/sbin/mcie-bureau
fi

INSTALLEE=$("$MC" --version 2>/dev/null || true)
[ "$INSTALLEE" = "$NOUVELLE" ] || { echo "ERREUR : copie incomplète (version lue : ${INSTALLEE:-aucune}, attendue : $NOUVELLE)."; exit 1; }
echo "Code $NOUVELLE copié dans $DEST."

# Administrateur (première installation seulement)
if ! "$MC" --a-admin; then
	if [ -n "${MCIESERVER_ADMIN_PASSWORD:-}" ]; then
		"$MC" --set-password --password-env MCIESERVER_ADMIN_PASSWORD
	else
		"$MC" --mot-de-passe-defaut
	fi
fi
if [ -n "$HOTE" ] || [ -n "$DOMAINE" ]; then
	"$MC" ${HOTE:+--hostname "$HOTE"} ${DOMAINE:+--domaine "$DOMAINE"}
fi
"$MC" --certificat

# Service
install -m 644 "$SRC/mcie-server-admin.service" /etc/systemd/system/mcie-server-admin.service
systemctl daemon-reload
systemctl enable mcie-server-admin >/dev/null 2>&1
systemctl restart mcie-server-admin

# Modules de base à la première installation : pare-feu, fail2ban, heure, statistiques, mises à jour automatiques, sauvegarde.
# MCIE Mail déjà présent : il gère lui-même son pare-feu nftables, on ne le remplace pas.
if [ -z "$ANCIENNE" ] && [ "$MINIMAL" = 0 ]; then
	BASE="fail2ban,ntp,supervision,majauto,sauvegarde"
	if [ -d /opt/mc-email-admin ]; then
		echo "MCIE Mail est installé ici : le pare-feu reste celui de MCIE Mail (activez « Pare-feu et passerelle » plus tard si vous le souhaitez)."
	else
		BASE="parefeu,$BASE"
	fi
	echo "== Modules de base : $BASE"
	"$MC" --installer-modules "$BASE" --sans-retour || echo "ATTENTION : modules de base incomplets (portail › Centre logiciel)."
fi
if [ -n "$PROFIL" ] || [ -n "$APPLIS" ]; then
	echo "== Profil ${PROFIL:-aucun} ; applications : ${APPLIS:-aucune}"
	set -- --sans-retour
	[ -n "$PROFIL" ] && set -- "$@" --profil "$PROFIL"
	[ -n "$APPLIS" ] && set -- "$@" --installer-modules "$APPLIS"
	"$MC" "$@" || echo "ATTENTION : installation incomplète (portail › Centre logiciel)."
elif [ -n "$ANCIENNE" ]; then
	echo "== Application de la configuration (mise à jour)"
	"$MC" --apply --sans-retour || echo "ATTENTION : application incomplète (portail › Appliquer)."
fi

# Serveur : jamais de veille, SSH avec tous les droits (comme MCIE Mail)
[ -x /usr/local/sbin/mcie-energie ] && { /usr/local/sbin/mcie-energie || true; }
# Bureau graphique présent : menu, raccourcis et fond d'écran
if [ -x /usr/local/sbin/mcie-bureau ] && { [ -x /usr/bin/xfce4-session ] || ls /usr/share/xsessions/*.desktop >/dev/null 2>&1; }; then
	echo "== Bureau graphique"
	/usr/local/sbin/mcie-bureau || echo "ATTENTION : intégration au bureau incomplète (sudo mcie-bureau)."
fi

systemctl restart mcie-server-admin
sleep 2
if systemctl is-active --quiet mcie-server-admin; then ETAT="actif"; else ETAT="ARRÊTÉ (journalctl -u mcie-server-admin)"; fi
IP=$(hostname -I 2>/dev/null | awk '{print $1}')
PORT=$("$MC" --ports | awk 'NR==1{print $1}')
echo
echo "=================================================================="
echo " MCIE Server $NOUVELLE${ANCIENNE:+ (avant : $ANCIENNE)} — service : $ETAT"
echo " Portail : https://${IP:-IP-DU-SERVEUR}:${PORT:-10990}   (certificat auto-signé : acceptez l'alerte du navigateur)"
if "$MC" --mdp-defaut >/dev/null 2>&1; then
	echo " Connexion : identifiant « admin », mot de passe « admin » — à changer à la première connexion."
fi
echo "=================================================================="
echo "Assistant en console : sudo mcie-config   |   modules : mcie-server --modules"
echo "Diagnostic : sudo mcie-server --diagnostic   |   réparation : sudo mcie-reparer   |   rapport : sudo mcie-rapport"
echo "Mise à jour depuis GitHub : sudo mcie-mise-a-jour   |   https://github.com/mcie-project/mcie-server"
