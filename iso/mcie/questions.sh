#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server — questions posées par l'installateur Debian (juste avant le partitionnement).
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
# Exécuté dans l'environnement de l'installateur (busybox), via partman/early_command.
# Les réponses sont gardées dans /var/lib/mcie (mémoire de l'installateur), puis copiées par late.sh.

. /usr/share/debconf/confmodule

REP=/var/lib/mcie
mkdir -p "$REP"
chmod 700 "$REP"
# Déjà répondu (partman peut être relancé) : on ne redemande pas.
[ -e "$REP/fait" ] && exit 0

db_x_loadtemplatefile /cdrom/mcie/mcie.templates mcie

AUTO=/cdrom/mcie/reponses.cfg
# Valeur donnée sur la ligne du noyau (entrées « MCIE Server — serveur / bureau » du menu de démarrage)
noyau() {
	for a in $(cat /proc/cmdline 2>/dev/null); do
		case "$a" in "$1"=*) echo "${a#"$1"=}"; return ;; esac
	done
}
lire() { [ -f "$AUTO" ] && sed -n "s/^$1=//p" "$AUTO" | head -n 1 | tr -d '\r'; }

# 0. Type d'installation : serveur (ligne de commande) ou bureau graphique Xfce
T=$(noyau mcie_type)
[ -z "$T" ] && T=$(lire TYPE | tr 'A-Z' 'a-z')
case "$T" in serveur|bureau) ;; *)
	[ -f /cdrom/mcie/bureau ] && db_set mcie/type bureau
	db_input critical mcie/type || true
	db_go || true
	db_get mcie/type; T="$RET" ;;
esac
[ "$T" = bureau ] || T=serveur
printf '%s' "$T" > "$REP/type"
if [ "$T" = bureau ]; then
	db_set tasksel/first "standard, ssh-server, desktop, xfce-desktop"
	db_get pkgsel/include
	db_set pkgsel/include "$RET task-desktop task-xfce-desktop firefox-esr firefox-esr-l10n-fr lightdm network-manager-gnome x11-xserver-utils xfce4-power-manager gvfs-backends"
	logger -t mcie "type d'installation : bureau graphique Xfce"
else
	logger -t mcie "type d'installation : serveur en ligne de commande"
fi

# Installation sans questions : reponses.cfg (TYPE, DOMAINE, HOTE, PROFIL, [APPLIS], [MDP_ADMIN], [EMAIL_LE])
if [ -f "$AUTO" ]; then
	DOMAINE=$(lire DOMAINE | tr 'A-Z' 'a-z'); HOTE=$(lire HOTE | tr 'A-Z' 'a-z'); PROFIL=$(lire PROFIL); P1=$(lire MDP_ADMIN)
	if [ -n "$DOMAINE" ] && [ -n "$HOTE" ]; then
		umask 077
		printf '%s' "$DOMAINE" > "$REP/domaine"
		printf '%s' "$HOTE" > "$REP/hostname"
		printf '%s' "${PROFIL:-fichiers}" > "$REP/profil"
		A=$(lire APPLIS | tr -d ' ' | tr 'A-Z-' 'a-z_'); [ -n "$A" ] && printf '%s' "$A" > "$REP/applis"
		if [ ${#P1} -ge 12 ]; then printf '%s' "$P1" > "$REP/mdp"; fi
		E=$(lire EMAIL_LE | tr -d ' '); [ -n "$E" ] && printf '%s' "$E" > "$REP/email_le"
		: > "$REP/fait"
		exit 0
	fi
	logger -t mcie "reponses.cfg ignoré : DOMAINE ou HOTE absent"
fi

valide() {
	echo "$1" | grep -Eq '^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$'
}

# Valeurs proposées : celles saisies à l'étape « réseau »
db_get netcfg/get_hostname; MACHINE="$RET"
db_get netcfg/get_domain; DOM_RESEAU="$RET"
case "$DOM_RESEAU" in ""|*.lan|*.local|*.home|*.internal|exemple.fr) DOM_RESEAU="" ;; esac

# 1. Profil de modules
P=$(noyau mcie_profil)
if [ -z "$P" ]; then
	db_input critical mcie/profil || true
	db_go || true
	db_get mcie/profil; P="$RET"
fi
case "$P" in fichiers|passerelle|ad|web|webcomplet|complet|mcie|applis|aucun) ;; *) P=fichiers ;; esac

# 1 bis. Applications (GLPI, OCS Inventory, Zabbix, Kanboard, Nextcloud), dernières versions
APPLIS=$(noyau mcie_applis | tr -c 'a-z0-9_,\n' ',')
if [ -z "$APPLIS" ]; then
	db_input critical mcie/applis || true
	db_go || true
	db_get mcie/applis
	APPLIS=$(echo "$RET" | tr -d ' ')
fi

# 2. Domaine
db_get mcie/domaine
[ -n "$RET" ] || db_set mcie/domaine "$DOM_RESEAU"
while :; do
	db_input critical mcie/domaine || true
	db_go || true
	db_get mcie/domaine
	DOMAINE=$(echo "$RET" | tr 'A-Z' 'a-z' | tr -d ' ')
	if [ -z "$DOMAINE" ] || valide "$DOMAINE"; then break; fi
	db_input critical mcie/domaine-invalide || true
	db_go || true
	db_fset mcie/domaine seen false
done

# 3. Nom complet du serveur (seulement si un domaine est donné)
HOTE=""
if [ -n "$DOMAINE" ]; then
	db_get mcie/hostname
	[ -n "$RET" ] || db_set mcie/hostname "${MACHINE:-serveur}.$DOMAINE"
	while :; do
		db_input critical mcie/hostname || true
		db_go || true
		db_get mcie/hostname
		HOTE=$(echo "$RET" | tr 'A-Z' 'a-z' | tr -d ' ')
		if valide "$HOTE"; then break; fi
		db_input critical mcie/domaine-invalide || true
		db_go || true
		db_fset mcie/hostname seen false
	done
fi

# 4. E-mail Let's Encrypt (facultatif)
EMAIL_LE=""
if [ -n "$HOTE" ]; then
	db_input critical mcie/email-le || true
	db_go || true
	db_get mcie/email-le
	EMAIL_LE=$(echo "$RET" | tr -d ' ')
	echo "$EMAIL_LE" | grep -Eq '^[^@ ]+@[^@ ]+\.[^@ ]+$' || EMAIL_LE=""
fi

# Pas de question de mot de passe : compte « admin », mot de passe initial « admin »,
# que le portail oblige à changer à la première connexion.
umask 077
printf '%s' "$DOMAINE" > "$REP/domaine"
printf '%s' "$HOTE" > "$REP/hostname"
printf '%s' "$P" > "$REP/profil"
[ -n "$APPLIS" ] && printf '%s' "$APPLIS" > "$REP/applis"
[ -n "$EMAIL_LE" ] && printf '%s' "$EMAIL_LE" > "$REP/email_le"
: > "$REP/fait"
exit 0
