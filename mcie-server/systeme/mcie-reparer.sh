#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server — réparation générale : droits, certificat, paquets manquants, configuration, services arrêtés.
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#   sudo mcie-reparer        répare ce qui peut l'être, puis affiche le diagnostic
set -u
[ "$(id -u)" = 0 ] || { echo "Lancez en administrateur : sudo mcie-reparer"; exit 1; }
echo "== Paquets interrompus"
DEBIAN_FRONTEND=noninteractive dpkg --configure -a || true
echo "== Portail MCIE Server"
systemctl daemon-reload
systemctl enable mcie-server-admin >/dev/null 2>&1
systemctl restart mcie-server-admin || echo "Le portail ne démarre pas : journalctl -u mcie-server-admin -n 50"
echo "== Réparation des modules"
/usr/local/sbin/mcie-server --reparer
echo
echo "== Diagnostic"
/usr/local/sbin/mcie-server --diagnostic
echo
echo "Toujours un problème ? sudo mcie-rapport, puis joignez le fichier à https://github.com/mcie-project/mcie-server/issues"
