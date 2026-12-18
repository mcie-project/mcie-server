#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# =====================================================================
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#  MCIE Server — intégration au bureau graphique (Xfce, et tout bureau XDG)
#  Installé par install.sh sous le nom : mcie-bureau
#
#    sudo mcie-bureau            installe (ou met à jour) :
#        - le sous-menu « MCIE Server » du menu Applications :
#            MCIE Server Administration, Utilisateurs, Dossiers partagés, Diagnostic, Réparer, Rapport, Guides
#        - les icônes MCIE, et les raccourcis sur le bureau de chaque utilisateur
#        - le fond d'écran MCIE Server (même style que le menu de démarrage de l'ISO)
#          pour tous les utilisateurs, et pour l'écran de connexion (LightDM)
#    sudo mcie-bureau --retirer  enlève menu, icônes, raccourcis automatiques et fond
#
#  Sans bureau graphique installé, les entrées sont posées quand même : elles
#  apparaîtront si un bureau est ajouté plus tard (relancez alors sudo mcie-bureau).
# =====================================================================
set -u
ICI="$(cd "$(dirname "$0")" && pwd)"
PARTAGE=/usr/local/share/mcie-server
APPS=/usr/share/applications
FONDS=/usr/share/backgrounds/mcie-server
FOND="$FONDS/mcie-server-fond-1920x1080.png"
LIB=/usr/local/lib/mcie-server

[ "$(id -u)" = 0 ] || { echo "Lancez en administrateur : sudo mcie-bureau"; exit 1; }

retirer() {
	rm -f "$APPS"/mcies-*.desktop
	rm -f /etc/xdg/menus/applications-merged/mcie-server.menu /usr/share/desktop-directories/mcie-server.directory
	rm -f /etc/xdg/autostart/mcie-server-session.desktop
	for t in 48 128 256; do rm -f /usr/share/icons/hicolor/${t}x${t}/apps/mcies-*.png; done
	command -v update-alternatives >/dev/null && update-alternatives --remove desktop-background "$FOND" >/dev/null 2>&1
	rm -rf "$FONDS" "$LIB/session-bureau.sh"
	X=/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-desktop.xml
	if grep -q 'MCIE Server' "$X" 2>/dev/null; then rm -f "$X"; [ -f "$X.avant-mcie" ] && mv "$X.avant-mcie" "$X"; fi
	rm -f /usr/share/lightdm/lightdm-gtk-greeter.conf.d/99-mcie-server.conf
	command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor 2>/dev/null
	echo "Intégration MCIE Server retirée du bureau (les raccourcis déjà copiés sur les bureaux restent)."
}
[ "${1:-}" = "--retirer" ] && { retirer; exit 0; }

# ------------------------------------------------------------------ adresses
PORT=$(mcie-server --ports 2>/dev/null | awk 'NR==1{print $1}'); PORT=${PORT:-10990}
# Nom complet (celui du certificat), sinon localhost
NOM=$(hostname -f 2>/dev/null || true)
case "$NOM" in *.*) ;; *) NOM=localhost ;; esac
ADMIN="https://$NOM:$PORT"
DOC=/usr/share/doc/mcie-server

# ------------------------------------------------------------------ icônes et fonds
mkdir -p "$PARTAGE" "$FONDS" "$LIB"
for t in 48 128 256; do mkdir -p /usr/share/icons/hicolor/${t}x${t}/apps; done
for v in admin utilisateurs partages diagnostic guides reparer rapport; do
	if [ -f "$ICI/mcies-$v.png" ]; then
		install -m 644 "$ICI/mcies-$v.png" /usr/share/icons/hicolor/256x256/apps/mcies-$v.png
		for t in 48 128; do
			[ -f "$ICI/mcies-$v-$t.png" ] && install -m 644 "$ICI/mcies-$v-$t.png" /usr/share/icons/hicolor/${t}x${t}/apps/mcies-$v.png
		done
	fi
done
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor 2>/dev/null
for f in "$ICI"/mcie-server-fond-*.png; do [ -f "$f" ] && install -m 644 "$f" "$FONDS/"; done

# ------------------------------------------------------------------ menu Applications › MCIE Server
mkdir -p /usr/share/desktop-directories /etc/xdg/menus/applications-merged
cat > /usr/share/desktop-directories/mcie-server.directory <<'EOF'
[Desktop Entry]
Type=Directory
Name=MCIE Server
Comment=Serveur d'infrastructure MCIE Server : administration, utilisateurs, partages, guides
Icon=mcies-admin
EOF
cat > /etc/xdg/menus/applications-merged/mcie-server.menu <<'EOF'
<!DOCTYPE Menu PUBLIC "-//freedesktop//DTD Menu 1.0//EN" "http://www.freedesktop.org/standards/menu-spec/1.0/menu.dtd">
<Menu>
  <Name>Applications</Name>
  <Menu>
    <Name>MCIE Server</Name>
    <Directory>mcie-server.directory</Directory>
    <Include><Category>X-MCIE-Server</Category></Include>
  </Menu>
</Menu>
EOF

entree() {  # fichier nom commentaire commande icône catégories
	cat > "$APPS/$1" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=$2
Comment=$3
Exec=$4
Icon=$5
Terminal=false
Categories=$6
StartupNotify=true
EOF
	chmod 644 "$APPS/$1"
}
entree mcies-admin.desktop "MCIE Server Administration" "Portail d'administration du serveur ($ADMIN)" \
	"xdg-open $ADMIN" mcies-admin "X-MCIE-Server;System;Network;"
entree mcies-utilisateurs.desktop "Utilisateurs et groupes" "Comptes, groupes et mots de passe ($ADMIN/utilisateurs)" \
	"xdg-open $ADMIN/utilisateurs" mcies-utilisateurs "X-MCIE-Server;System;"
entree mcies-partages.desktop "Dossiers partagés" "Ouvre les partages réseau de ce serveur (smb://localhost)" \
	"xdg-open smb://localhost/" mcies-partages "X-MCIE-Server;System;FileManager;"
entree mcies-diagnostic.desktop "Diagnostic MCIE Server" "Vérification de bout en bout du serveur ($ADMIN/diagnostic)" \
	"xdg-open $ADMIN/diagnostic" mcies-diagnostic "X-MCIE-Server;System;"
entree mcies-reparer.desktop "Réparer MCIE Server" "Vérifie et répare les services, les paquets et la configuration (sudo mcie-reparer)" \
	"/usr/local/sbin/mcie-terminal mcie-reparer" mcies-reparer "X-MCIE-Server;System;"
entree mcies-rapport.desktop "Rapport MCIE Server" "Rapport complet de la machine, sans mot de passe (sudo mcie-rapport)" \
	"/usr/local/sbin/mcie-terminal mcie-rapport" mcies-rapport "X-MCIE-Server;System;"
entree mcies-mise-a-jour.desktop "Mise à jour MCIE Server" "Dernière version depuis GitHub (sudo mcie-mise-a-jour)" \
	"/usr/local/sbin/mcie-terminal mcie-mise-a-jour" mcies-reparer "X-MCIE-Server;System;"
entree mcies-langue.desktop "Remettre le bureau en français" "Corrige les menus affichés dans une autre langue (mcie-langue)" \
	"/usr/local/sbin/mcie-terminal mcie-langue" mcies-reparer "X-MCIE-Server;System;Settings;"
entree mcies-guides.desktop "Guides MCIE Server" "Manuels et guides PDF de MCIE Server" \
	"xdg-open $DOC" mcies-guides "X-MCIE-Server;Documentation;"
command -v update-desktop-database >/dev/null && update-desktop-database -q "$APPS" 2>/dev/null

# ------------------------------------------------------------------ fond d'écran par défaut
# Debian : alternative « desktop-background » (utilisée par Xfce, GNOME, LightDM pour les nouveaux comptes)
if command -v update-alternatives >/dev/null && [ -e /usr/share/images/desktop-base/desktop-background ]; then
	update-alternatives --install /usr/share/images/desktop-base/desktop-background desktop-background "$FOND" 90 >/dev/null 2>&1
	update-alternatives --set desktop-background "$FOND" >/dev/null 2>&1
fi
# Écran de connexion LightDM (GTK greeter) : fichier principal + dossier lu après 01_debian.conf
if [ -d /etc/lightdm ]; then
	G=/etc/lightdm/lightdm-gtk-greeter.conf
	[ -f "$G" ] && [ ! -f "$G.avant-mcie" ] && cp "$G" "$G.avant-mcie"
	[ -f "$G" ] || printf '[greeter]\n' > "$G"
	grep -q '^\[greeter\]' "$G" || printf '[greeter]\n' >> "$G"
	sed -i '/^#\{0,1\}background=/d' "$G"
	sed -i "s#^\[greeter\]#[greeter]\nbackground=$FOND#" "$G"
	mkdir -p /usr/share/lightdm/lightdm-gtk-greeter.conf.d
	printf '[greeter]\nbackground=%s\n' "$FOND" > /usr/share/lightdm/lightdm-gtk-greeter.conf.d/99-mcie-server.conf
fi

# ------------------------------------------------------------------ à chaque ouverture de session
cat > "$LIB/session-bureau.sh" <<'EOS'
#!/bin/sh
# MCIE Server : raccourcis sur le bureau et fond d'écran, à l'ouverture de session (Xfce).
# Le fond est posé sur chaque écran branché et chaque espace de travail, même si xfdesktop n'a encore créé
# aucune propriété (compte neuf, machine physique). Relance à la main : /usr/local/lib/mcie-server/session-bureau.sh --forcer
FOND=__FOND__
APPS=__APPS__
BUREAU=$(xdg-user-dir DESKTOP 2>/dev/null)
[ -n "$BUREAU" ] && [ "$BUREAU" != "$HOME" ] || BUREAU="$HOME/Bureau"
mkdir -p "$BUREAU"
for n in mcies-admin mcies-utilisateurs mcies-diagnostic mcies-reparer mcies-rapport; do
	S=$APPS/$n.desktop; F="$BUREAU/$n.desktop"
	[ -f "$S" ] || continue
	cmp -s "$S" "$F" || cp "$S" "$F"
	chmod 755 "$F"
	command -v gio >/dev/null 2>&1 && gio set -t string "$F" metadata::xfce-exe-checksum "$(sha256sum "$F" | cut -d' ' -f1)" 2>/dev/null
done
# Énergie (MCIE Server) : écran jamais éteint, jamais de veille, capot fermé = rien
command -v xset >/dev/null 2>&1 && [ -n "${DISPLAY:-}" ] && xset s off s noblank -dpms 2>/dev/null
if command -v xfconf-query >/dev/null 2>&1; then
	pm() { xfconf-query -c xfce4-power-manager -p "/xfce4-power-manager/$1" -s "$3" 2>/dev/null || xfconf-query -c xfce4-power-manager -p "/xfce4-power-manager/$1" -n -t "$2" -s "$3" 2>/dev/null; }
	pm dpms-enabled bool false; pm blank-on-ac int 0; pm blank-on-battery int 0
	pm dpms-on-ac-sleep uint 0; pm dpms-on-ac-off uint 0; pm dpms-on-battery-sleep uint 0; pm dpms-on-battery-off uint 0
	pm inactivity-on-ac uint 14; pm inactivity-on-battery uint 14
	pm lid-action-on-ac uint 0; pm lid-action-on-battery uint 0; pm logind-handle-lid-switch bool true
	pm lock-screen-suspend-hibernate bool false
	xfconf-query -c xfce4-screensaver -p /saver/enabled -s false 2>/dev/null || xfconf-query -c xfce4-screensaver -p /saver/enabled -n -t bool -s false 2>/dev/null
	xfconf-query -c xfce4-screensaver -p /saver/idle-activation/enabled -s false 2>/dev/null || xfconf-query -c xfce4-screensaver -p /saver/idle-activation/enabled -n -t bool -s false 2>/dev/null
fi
command -v xfconf-query >/dev/null 2>&1 && [ -f "$FOND" ] || exit 0
MARQUE="$HOME/.config/mcie-server/fond-$(stat -c %Y "$FOND" 2>/dev/null || echo 0)"
[ -f "$MARQUE" ] && [ "${1:-}" != "--forcer" ] && exit 0
# attendre le bureau (xfdesktop), 40 s au plus
i=0; while [ $i -lt 40 ] && ! pgrep -u "$(id -u)" -x xfdesktop >/dev/null 2>&1; do sleep 1; i=$((i + 1)); done
sleep 3
poser() {  # poser PROPRIETE TYPE VALEUR
	xfconf-query -c xfce4-desktop -p "$1" -s "$3" 2>/dev/null || xfconf-query -c xfce4-desktop -p "$1" -n -t "$2" -s "$3" 2>/dev/null
}
# écrans branchés (noms xrandr : HDMI-1, eDP-1, Virtual-1…), sinon noms courants
ECRANS=$(xrandr --listmonitors 2>/dev/null | awk 'NR>1{print $NF}')
[ -n "$ECRANS" ] || ECRANS=$(xrandr 2>/dev/null | awk '/ connected/{print $1}')
[ -n "$ECRANS" ] || ECRANS="Virtual-1 VGA-1 HDMI-1 HDMI-2 DP-1 DP-2 eDP-1 LVDS-1 DVI-D-1"
NB=$(xfconf-query -c xfwm4 -p /general/workspace_count 2>/dev/null); case "$NB" in ''|*[!0-9]*) NB=4 ;; esac
CHEMINS=$(xfconf-query -c xfce4-desktop -l 2>/dev/null | grep '/last-image$' | sed 's#/last-image$##')
for e in $ECRANS 0; do
	w=0; while [ $w -lt "$NB" ]; do CHEMINS="$CHEMINS /backdrop/screen0/monitor$e/workspace$w"; w=$((w + 1)); done
done
n=0
for c in $CHEMINS; do
	poser "$c/last-image" string "$FOND" && n=$((n + 1))
	poser "$c/image-style" int 5
	poser "$c/color-style" int 0
done
xfdesktop --reload >/dev/null 2>&1 &
if [ $n -gt 0 ]; then
	mkdir -p "$HOME/.config/mcie-server"
	for v in "$HOME/.config/mcie-server"/fond-*; do [ -f "$v" ] && rm -f "$v"; done
	touch "$MARQUE"
fi
exit 0
EOS
sed -i -e "s#__FOND__#$FOND#" -e "s#__APPS__#$APPS#" "$LIB/session-bureau.sh"
chmod 755 "$LIB/session-bureau.sh"
mkdir -p /etc/xdg/autostart
printf '[Desktop Entry]\nType=Application\nName=MCIE Server : raccourcis et fond d'"'"'écran\nExec=%s\nNoDisplay=true\nX-GNOME-Autostart-Phase=Applications\n' "$LIB/session-bureau.sh" \
	> /etc/xdg/autostart/mcie-server-session.desktop

# Fond pour les nouveaux comptes Xfce (avant leur première session) : fichier système (l'original est gardé)
X=/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-desktop.xml
mkdir -p "$(dirname "$X")"
[ -f "$X" ] && ! grep -q 'MCIE' "$X" && cp "$X" "$X.avant-mcie"
cat > "$X" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!-- MCIE Server : fond d'écran par défaut (original : xfce4-desktop.xml.avant-mcie) -->
<channel name="xfce4-desktop" version="1.0">
  <property name="backdrop" type="empty">
    <property name="screen0" type="empty">
      <property name="monitor0" type="empty">
        <property name="workspace0" type="empty">
          <property name="last-image" type="string" value="$FOND"/>
          <property name="image-style" type="int" value="5"/>
        </property>
      </property>
      <property name="monitorVirtual-1" type="empty">
        <property name="workspace0" type="empty">
          <property name="last-image" type="string" value="$FOND"/>
          <property name="image-style" type="int" value="5"/>
        </property>
      </property>
      <property name="monitorVGA-1" type="empty">
        <property name="workspace0" type="empty">
          <property name="last-image" type="string" value="$FOND"/>
          <property name="image-style" type="int" value="5"/>
        </property>
      </property>
      <property name="monitorHDMI-1" type="empty">
        <property name="workspace0" type="empty">
          <property name="last-image" type="string" value="$FOND"/>
          <property name="image-style" type="int" value="5"/>
        </property>
      </property>
      <property name="monitorDP-1" type="empty">
        <property name="workspace0" type="empty">
          <property name="last-image" type="string" value="$FOND"/>
          <property name="image-style" type="int" value="5"/>
        </property>
      </property>
      <property name="monitoreDP-1" type="empty">
        <property name="workspace0" type="empty">
          <property name="last-image" type="string" value="$FOND"/>
          <property name="image-style" type="int" value="5"/>
        </property>
      </property>
      <property name="monitorLVDS-1" type="empty">
        <property name="workspace0" type="empty">
          <property name="last-image" type="string" value="$FOND"/>
          <property name="image-style" type="int" value="5"/>
        </property>
      </property>
    </property>
  </property>
</channel>
EOF

# Comptes existants : raccourcis tout de suite (le fond sera posé à leur prochaine ouverture de session)
for maison in /home/*; do
	[ -d "$maison" ] || continue
	u=$(stat -c %U "$maison"); g=$(stat -c %G "$maison")
	B="$maison/Bureau"; [ -d "$maison/Desktop" ] && [ ! -d "$B" ] && B="$maison/Desktop"
	mkdir -p "$B"
	for n in mcies-admin mcies-utilisateurs mcies-diagnostic mcies-reparer mcies-rapport; do cp "$APPS/$n.desktop" "$B/$n.desktop" && chmod 755 "$B/$n.desktop"; done
	chown "$u:$g" "$B" "$B"/mcies-*.desktop 2>/dev/null
done

# Fond tout de suite pour les sessions ouvertes (sinon à la prochaine ouverture de session)
if command -v xfconf-query >/dev/null 2>&1; then
	for pid in $(pgrep -x xfdesktop 2>/dev/null); do
		u=$(ps -o user= -p "$pid" | tr -d ' ')
		bus=$(tr '\0' '\n' < /proc/$pid/environ 2>/dev/null | sed -n 's/^DBUS_SESSION_BUS_ADDRESS=//p')
		xa=$(tr '\0' '\n' < /proc/$pid/environ 2>/dev/null | sed -n 's/^XAUTHORITY=//p')
		dp=$(tr '\0' '\n' < /proc/$pid/environ 2>/dev/null | sed -n 's/^DISPLAY=//p')
		[ -n "$u" ] && [ -n "$bus" ] && su "$u" -s /bin/sh -c "DBUS_SESSION_BUS_ADDRESS='$bus' DISPLAY='${dp:-:0}' XAUTHORITY='$xa' $LIB/session-bureau.sh --forcer" >/dev/null 2>&1 || true
	done
fi

echo "MCIE Server sur le bureau :"
echo "  menu Applications › MCIE Server : Administration ($ADMIN), Utilisateurs, Dossiers partagés, Diagnostic, Réparer, Rapport, Mise à jour, Guides"
echo "  raccourcis sur le bureau et fond d'écran $FOND"
[ -x /usr/bin/xfce4-session ] || [ -d /usr/share/xsessions ] || echo "  (aucun bureau graphique installé : les entrées apparaîtront si vous en ajoutez un)"
exit 0
