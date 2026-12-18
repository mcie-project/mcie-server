#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# mcie-langue : remet tout le système et le bureau en français de France (fr_FR.UTF-8)
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#
# Corrige les menus affichés dans une autre langue ou une langue régionale (par exemple Paramètres › Alimentation) :
# variable LANGUAGE ou langue de session (LightDM / AccountsService / ~/.dmrc) différente de fr_FR, locale non générée,
# traductions françaises absentes.
#
#   sudo mcie-langue            applique (puis fermez la session ou redémarrez)
#   sudo mcie-langue --etat     affiche la langue de chaque niveau, sans rien changer
set -u
L=fr_FR.UTF-8
LG=fr_FR:fr
[ "$(id -u)" = 0 ] || { echo "Lancez : sudo mcie-langue"; exit 1; }

etat() {
	echo "== Langue du système"
	echo "  /etc/default/locale : $(tr '\n' ' ' < /etc/default/locale 2>/dev/null)"
	echo "  locales générées    : $(locale -a 2>/dev/null | grep -iE '^(fr|oc|br|ca|eu|co|gsw|wa)' | tr '\n' ' ')"
	for f in /var/lib/AccountsService/users/*; do
		[ -f "$f" ] && echo "  AccountsService $(basename "$f") : $(grep -E '^(Language|FormatsLocale)=' "$f" | tr '\n' ' ')"
	done
	for h in /home/*; do
		[ -d "$h" ] || continue
		[ -f "$h/.dmrc" ] && echo "  $h/.dmrc : $(grep -i '^Language' "$h/.dmrc")"
		grep -HnE '^(export )?(LANG|LANGUAGE|LC_ALL)=' "$h/.profile" "$h/.bashrc" "$h/.xsessionrc" "$h/.pam_environment" 2>/dev/null | sed 's/^/  /'
	done
	grep -HnE 'language|indicators' /etc/lightdm/lightdm-gtk-greeter.conf /usr/share/lightdm/lightdm-gtk-greeter.conf.d/*.conf 2>/dev/null | sed 's/^/  /'
}
if [ "${1:-}" = "--etat" ]; then etat; exit 0; fi

echo "== MCIE Server : tout passer en français ($L)"
export DEBIAN_FRONTEND=noninteractive
# 1. locale générée et par défaut
if [ -f /etc/locale.gen ]; then
	sed -i "s/^# *\($L UTF-8\)/\1/" /etc/locale.gen
	grep -q "^$L UTF-8" /etc/locale.gen || echo "$L UTF-8" >> /etc/locale.gen
fi
command -v locale-gen >/dev/null || apt-get install -y locales >/dev/null 2>&1
locale-gen >/dev/null 2>&1 || true
cat > /etc/default/locale <<EOF
LANG=$L
LANGUAGE=$LG
EOF
echo "  /etc/default/locale : LANG=$L LANGUAGE=$LG"
# 2. traductions françaises du bureau et des applications (si le bureau est installé)
if dpkg -s xfce4 >/dev/null 2>&1 || dpkg -s xfce4-session >/dev/null 2>&1; then
	apt-get install -y --no-install-recommends task-french task-french-desktop >/dev/null 2>&1 || apt-get install -y --no-install-recommends task-french >/dev/null 2>&1 || true
	echo "  paquets de langue française installés (task-french)"
fi
# 3. session graphique : forcer le français à chaque ouverture de session
mkdir -p /etc/X11/Xsession.d
cat > /etc/X11/Xsession.d/40mcie-langue <<EOF
# MCIE Server : bureau toujours en français (mcie-langue)
LANG=$L
LANGUAGE=$LG
export LANG LANGUAGE
unset LC_ALL
EOF
# 4. utilisateurs : AccountsService (LightDM) et ~/.dmrc
mkdir -p /var/lib/AccountsService/users
getent passwd | awk -F: '$3>=1000 && $3<60000 {print $1":"$6}' | while IFS=: read -r u h; do
	f=/var/lib/AccountsService/users/$u
	if [ -f "$f" ]; then
		sed -i '/^Language=/d; /^FormatsLocale=/d' "$f"
		grep -q '^\[User\]' "$f" || sed -i '1i [User]' "$f"
		sed -i "/^\[User\]/a Language=$L\nFormatsLocale=$L" "$f"
	else
		printf '[User]\nLanguage=%s\nFormatsLocale=%s\n' "$L" "$L" > "$f"
	fi
	if [ -d "$h" ]; then
		if [ -f "$h/.dmrc" ]; then sed -i '/^Language=/d' "$h/.dmrc"; grep -q '^\[Desktop\]' "$h/.dmrc" || echo '[Desktop]' >> "$h/.dmrc"; sed -i "/^\[Desktop\]/a Language=$L" "$h/.dmrc"
		else printf '[Desktop]\nLanguage=%s\n' "$L" > "$h/.dmrc"; chown "$u" "$h/.dmrc" 2>/dev/null; fi
		chmod 644 "$h/.dmrc" 2>/dev/null
		for p in .profile .bashrc .xsessionrc .pam_environment; do
			[ -f "$h/$p" ] && sed -i -E '/^(export )?(LANGUAGE|LC_ALL)=/d' "$h/$p"
		done
	fi
	echo "  utilisateur $u : $L"
done
# 5. écran de connexion : pas de choix de langue (évite une langue régionale choisie par erreur)
for g in /usr/share/lightdm/lightdm-gtk-greeter.conf.d/99-mcie.conf /etc/lightdm/lightdm-gtk-greeter.conf; do
	[ -f "$g" ] || continue
	if grep -q '^indicators=' "$g"; then sed -i -E 's/~language;?//' "$g"
	else grep -q '^\[greeter\]' "$g" && sed -i '/^\[greeter\]/a indicators=~host;~spacer;~clock;~spacer;~a11y;~power' "$g"; fi
done
echo
echo "Terminé. Fermez la session (ou redémarrez) : les menus, dont Paramètres › Alimentation, seront en français."
echo "Vérifier : sudo mcie-langue --etat"
