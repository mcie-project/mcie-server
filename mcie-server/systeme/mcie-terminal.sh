#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server : ouvre un terminal qui lance une commande d'administration (avec sudo) et attend avant de se fermer.
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
# Utilisé par les raccourcis « Réparer MCIE Server » et « Rapport MCIE Server » du bureau.
#   mcie-terminal mcie-reparer        mcie-terminal mcie-rapport
if [ -z "${MCIE_DANS_TERMINAL:-}" ] && [ -n "${DISPLAY:-}" ]; then
	for t in x-terminal-emulator xfce4-terminal gnome-terminal xterm; do
		command -v "$t" >/dev/null 2>&1 && exec "$t" -e env MCIE_DANS_TERMINAL=1 "$0" "$@"
	done
fi
echo "MCIE Server : sudo $* (mot de passe de votre compte)"
sudo "$@"
echo
printf 'Terminé. Appuyez sur Entrée pour fermer cette fenêtre. '
read -r _
