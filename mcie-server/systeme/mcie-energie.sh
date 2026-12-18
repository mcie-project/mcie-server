#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# =====================================================================
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#  MCIE Server — le serveur ne dort jamais
#  Installé par install.sh sous le nom : mcie-energie (lancé automatiquement)
#
#    sudo mcie-energie            jamais de veille ni de veille prolongée, rien à la fermeture
#                                 du capot, écran jamais éteint (console, bureau, écran de connexion)
#    sudo mcie-energie --retirer  remet le comportement normal de Debian
#    sudo mcie-energie --etat     affiche l'état
#
#  Le bouton marche/arrêt garde son rôle normal (arrêt propre) : il reste le seul moyen
#  d'éteindre la machine sans clavier.
# =====================================================================
set -u
[ "$(id -u)" = 0 ] || { echo "Lancez en administrateur : sudo mcie-energie"; exit 1; }
CIBLES="sleep.target suspend.target hibernate.target hybrid-sleep.target suspend-then-hibernate.target"
LOGIND=/etc/systemd/logind.conf.d/50-mcie-energie.conf
SLEEPC=/etc/systemd/sleep.conf.d/50-mcie-energie.conf
GRUBD=/etc/default/grub.d/50-mcie-energie.cfg
LDM=/etc/lightdm/lightdm.conf.d/50-mcie-energie.conf
XFPM=/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-power-manager.xml
XSAV=/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-screensaver.xml

etat() {
	echo "Cibles de veille (masked = jamais de veille) :"
	for c in $CIBLES; do printf '  %-30s %s\n' "$c" "$(systemctl is-enabled "$c" 2>/dev/null; true)"; done
	echo "Capot et touches de veille : $(grep -h '^HandleLidSwitch=' "$LOGIND" 2>/dev/null || echo 'réglage Debian par défaut (veille)')"
	echo "Écran de la console : consoleblank=$(cat /sys/module/kernel/parameters/consoleblank 2>/dev/null || echo '?') (0 = jamais éteint)"
}

case "${1:-}" in
--etat) etat; exit 0 ;;
--retirer)
	systemctl unmask $CIBLES >/dev/null 2>&1
	rm -f "$LOGIND" "$SLEEPC" "$GRUBD" "$LDM"
	grep -q 'MCIE Server' "$XFPM" 2>/dev/null && rm -f "$XFPM"
	grep -q 'MCIE Server' "$XSAV" 2>/dev/null && rm -f "$XSAV"
	command -v update-grub >/dev/null && update-grub >/dev/null 2>&1
	systemctl restart systemd-logind 2>/dev/null
	echo "Comportement normal de Debian remis (veille possible). Redémarrez pour l'écran de la console."
	exit 0 ;;
esac

# 1. Veille, veille prolongée et veille hybride rendues impossibles (même demandées par un programme)
systemctl mask $CIBLES >/dev/null 2>&1
mkdir -p "$(dirname "$SLEEPC")"
printf '# MCIE Server : le serveur ne se met jamais en veille\n[Sleep]\nAllowSuspend=no\nAllowHibernation=no\nAllowHybridSleep=no\nAllowSuspendThenHibernate=no\n' > "$SLEEPC"

# 2. Capot fermé, touches veille / veille prolongée, inactivité : rien ne se passe
mkdir -p "$(dirname "$LOGIND")"
cat > "$LOGIND" <<'EOF'
# MCIE Server : capot fermé = le serveur continue de fonctionner, rien n'est mis en veille ni éteint
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
HandleSuspendKey=ignore
HandleHibernateKey=ignore
IdleAction=ignore
EOF
# relu sans fermer les sessions ouvertes
systemctl kill -s HUP systemd-logind 2>/dev/null || systemctl restart systemd-logind 2>/dev/null

# 3. Écran de la console jamais éteint (immédiat + au démarrage)
for t in /dev/tty[1-6]; do [ -c "$t" ] && setterm --blank 0 --powerdown 0 --powersave off < "$t" > "$t" 2>/dev/null; done
{ echo 0 > /sys/module/kernel/parameters/consoleblank; } 2>/dev/null
if [ -d /etc/default ] && command -v update-grub >/dev/null 2>&1; then
	mkdir -p /etc/default/grub.d
	printf '# MCIE Server : écran de la console jamais éteint\nGRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT consoleblank=0"\n' > "$GRUBD"
	update-grub >/dev/null 2>&1 || echo "ATTENTION : update-grub a échoué (consoleblank=0 au prochain démarrage non garanti)."
fi

# 4. Bureau graphique : écran de connexion, Xfce (gestionnaire d'alimentation, économiseur d'écran)
if [ -d /etc/lightdm ]; then
	mkdir -p "$(dirname "$LDM")"
	printf '# MCIE Server : écran de connexion jamais éteint\n[Seat:*]\nxserver-command=X -s 0 -dpms\n' > "$LDM"
fi
if [ -x /usr/bin/xfce4-session ] || [ -d /etc/xdg/xfce4 ]; then
	mkdir -p "$(dirname "$XFPM")"
	cat > "$XFPM" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!-- MCIE Server : jamais de veille, écran jamais éteint, rien à la fermeture du capot -->
<channel name="xfce4-power-manager" version="1.0">
  <property name="xfce4-power-manager" type="empty">
    <property name="dpms-enabled" type="bool" value="false"/>
    <property name="blank-on-ac" type="int" value="0"/>
    <property name="blank-on-battery" type="int" value="0"/>
    <property name="dpms-on-ac-sleep" type="uint" value="0"/>
    <property name="dpms-on-ac-off" type="uint" value="0"/>
    <property name="dpms-on-battery-sleep" type="uint" value="0"/>
    <property name="dpms-on-battery-off" type="uint" value="0"/>
    <property name="inactivity-on-ac" type="uint" value="14"/>
    <property name="inactivity-on-battery" type="uint" value="14"/>
    <property name="lid-action-on-ac" type="uint" value="0"/>
    <property name="lid-action-on-battery" type="uint" value="0"/>
    <property name="logind-handle-lid-switch" type="bool" value="true"/>
    <property name="lock-screen-suspend-hibernate" type="bool" value="false"/>
  </property>
</channel>
EOF
	cat > "$XSAV" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!-- MCIE Server : pas d'économiseur d'écran (écran jamais éteint) -->
<channel name="xfce4-screensaver" version="1.0">
  <property name="saver" type="empty">
    <property name="enabled" type="bool" value="false"/>
    <property name="idle-activation" type="empty">
      <property name="enabled" type="bool" value="false"/>
    </property>
  </property>
</channel>
EOF
fi
echo "MCIE Server : jamais de veille ni de veille prolongée ; capot fermé = rien ; écran jamais éteint."
echo "Le bouton marche/arrêt arrête toujours proprement la machine. Pour revenir en arrière : sudo mcie-energie --retirer"
exit 0
