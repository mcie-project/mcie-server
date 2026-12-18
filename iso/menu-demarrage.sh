#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server — habillage du menu de démarrage de l'ISO (appelé par construire-iso.sh).
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#   sh menu-demarrage.sh DOSSIER-ISO-EXTRAIT DOSSIER-THEME "TITRE"
#
# BIOS (isolinux) : textes en ASCII (vesamenu n'affiche pas l'UTF-8), fond 640x480, couleurs MCIE, entrées « MCIE Server — serveur » et « — bureau Xfce ».
# UEFI (GRUB)     : thème MCIE complet (fond 1024x768, liste placée dans le panneau, barre de sélection cyan,
#                   compte à rebours), mêmes entrées, titres en français.
# Les entrées ajoutées passent « mcie_type=serveur|bureau » au noyau : l'installateur ne pose plus cette question.
set -eu
ISO="$1"; TH="$2"; TITRE="$3"

# ------------------------------------------------------------------ BIOS : isolinux
if [ -d "$ISO/isolinux" ]; then
	[ -f "$TH/fond-640x480.png" ] && [ -f "$ISO/isolinux/splash.png" ] && cp "$TH/fond-640x480.png" "$ISO/isolinux/splash.png"
	S="$ISO/isolinux/stdmenu.cfg"
	if [ -f "$S" ]; then
		sed -i -e '/^menu color /d' -e '/^menu tabmsg /d' "$S"
		cat >> "$S" <<'EOF'
menu color title	* #ffffffff #00000000 none
menu color border	* #00000000 #00000000 none
menu color unsel	* #ffcfe3ff #00000000 none
menu color hotkey	* #ff00d4ff #00000000 none
menu color sel		* #ffffffff #c01f6bff none
menu color hotsel	* #ff00d4ff #c01f6bff none
menu color disabled	* #ff6f89b3 #00000000 none
menu color tabmsg	* #ff8fd6ff #00000000 none
menu color help		* #ffb9cbe8 #00000000 none
menu color timeout_msg	* #ff8fd6ff #00000000 none
menu color timeout	* #ffffffff #00000000 none
menu tabmsg  
EOF
	fi
	for f in "$ISO"/isolinux/*.cfg; do
		[ -f "$f" ] || continue
		sed -i -e "s/^\([[:space:]]*menu title\).*/\1 $TITRE/" \
		       -e "s/menu label ^Graphical install$/menu label ^Installer MCIE Server (assistant graphique)/" \
		       -e "s/menu label ^Install$/menu label Installer MCIE Server (assistant ^texte)/" \
		       -e "s/menu label ^Advanced options$/menu label ^Options avancees (Debian)/" \
		       -e "s/menu label ^Accessible dark contrast installer menu$/menu label Menu a ^contraste eleve/" \
		       -e "s/menu label ^Help$/menu label ^Aide (Debian)/" "$f"
	done
	G="$ISO/isolinux/gtk.cfg"
	if [ -f "$G" ]; then
		K=$(sed -n 's/^[[:space:]]*kernel[[:space:]]\+//p' "$G" | head -n 1)
		A=$(sed -n 's/^[[:space:]]*append[[:space:]]\+//p' "$G" | head -n 1)
		if [ -n "$K" ] && [ -n "$A" ]; then
			AS=$(echo "$A" | sed 's/ --- / mcie_type=serveur --- /')
			AB=$(echo "$A" | sed 's/ --- / mcie_type=bureau --- /')
			printf 'label mcieserveur\n\tmenu label MCIE Server - serveur (^ligne de commande)\n\tkernel %s\n\tappend %s\nlabel miecbureau\n\tmenu label MCIE Server - bureau graphique ^Xfce\n\tkernel %s\n\tappend %s\n' \
				"$K" "$AS" "$K" "$AB" > "$ISO/isolinux/mcie.cfg"
			for m in "$ISO/isolinux/menu.cfg" "$ISO/isolinux/isolinux.cfg"; do
				[ -f "$m" ] && grep -q '^include gtk.cfg' "$m" && ! grep -q '^include mcie.cfg' "$m" && sed -i 's/^include gtk.cfg$/include gtk.cfg\ninclude mcie.cfg/' "$m"
			done
		fi
	fi
fi

# ------------------------------------------------------------------ UEFI : GRUB
C="$ISO/boot/grub/grub.cfg"
if [ -f "$C" ]; then
	mkdir -p "$ISO/boot/grub/theme/mcie"
	[ -f "$TH/fond-1024x768.png" ] && cp "$TH/fond-1024x768.png" "$ISO/boot/grub/mcie-fond.png"
	for p in "$TH"/select_*.png; do [ -f "$p" ] && cp "$p" "$ISO/boot/grub/theme/mcie/"; done
	cat > "$ISO/boot/grub/theme/mcie/theme.txt" <<'EOF'
# Thème GRUB MCIE Server (même graphisme que le portail et le fond d'écran)
desktop-image: "/boot/grub/mcie-fond.png"
desktop-color: "#060c18"
title-text: ""
message-color: "#b9cbe8"

+ boot_menu {
	left = 19%
	top = 29%
	width = 62%
	height = 50%
	item_color = "#cfe3ff"
	selected_item_color = "#ffffff"
	item_height = 30
	item_padding = 10
	item_spacing = 6
	icon_width = 0
	icon_height = 0
	item_icon_space = 0
	selected_item_pixmap_style = "select_*.png"
	scrollbar = false
}

+ label {
	id = "__timeout__"
	left = 19%
	top = 80%
	width = 62%
	align = "center"
	color = "#8fd6ff"
	text = "Démarrage automatique dans %d s"
}
EOF
	# anciens fonds remplacés (si le thème n'est pas chargé, le fond reste celui de MCIE)
	sed -i 's|background_image \(-m [a-z]* \)\{0,1\}/[^ ;]*\.png|background_image /boot/grub/mcie-fond.png|g' "$C"
	sed -i 's|^\([[:space:]]*\)set gfxmode=.*|\1set gfxmode=1024x768,800x600,auto|' "$C"
	if grep -q '^[[:space:]]*set theme=' "$C"; then
		sed -i 's|^\([[:space:]]*\)set theme=.*|\1insmod gfxmenu\n\1insmod png\n\1set theme=/boot/grub/theme/mcie/theme.txt|' "$C"
	else
		sed -i '0,/^menuentry/s||insmod gfxmenu\ninsmod png\nset theme=/boot/grub/theme/mcie/theme.txt\nmenuentry|' "$C"
	fi
	for t in "$ISO"/boot/grub/theme/*; do
		[ -f "$t" ] && grep -q '^desktop-image' "$t" && sed -i 's|^desktop-image:.*|desktop-image: "/boot/grub/mcie-fond.png"|' "$t"
	done
	# Entrées MCIE : copies de « Graphical install » avec mcie_type=…, insérées juste avant elle
	if ! grep -q 'mcie_type=' "$C"; then
		awk -v t="$TITRE" '
		/^menuentry .*'"'"'Graphical install'"'"'/ && !fait {
			capt = 1; bloc = ""
		}
		capt { bloc = bloc $0 "\n"; if ($0 ~ /^}/) { capt = 0; fait = 1
			s = bloc; b = bloc
			sub(/menuentry[^{]*\{/, "menuentry --hotkey=l '"'"'MCIE Server - serveur (ligne de commande)'"'"' {", s)
			sub(/menuentry[^{]*\{/, "menuentry --hotkey=x '"'"'MCIE Server - bureau graphique Xfce'"'"' {", b)
			sub(/ --- /, " mcie_type=serveur --- ", s); sub(/ --- /, " mcie_type=bureau --- ", b)
			g = bloc; sub(/menuentry --hotkey=g '"'"'Graphical install'"'"'/, "menuentry --hotkey=g '"'"'Installer MCIE Server (assistant graphique)'"'"'", g)
			printf "%s%s%s", g, s, b; next }
			next }
		{ print }' "$C" > "$C.mcie" && mv "$C.mcie" "$C"
	fi
	sed -i -e "s/menuentry --hotkey=i 'Install'/menuentry --hotkey=i 'Installer MCIE Server (assistant texte)'/" \
	       -e "s/submenu --hotkey=a 'Advanced options \.\.\.'/submenu --hotkey=a 'Options avancées (Debian) ...'/" \
	       -e "s/menuentry --hotkey=h 'Help'/menuentry --hotkey=h 'Aide (Debian)'/" "$C"
fi
echo "   menu de démarrage : $TITRE (BIOS et UEFI, entrées serveur / bureau)"
