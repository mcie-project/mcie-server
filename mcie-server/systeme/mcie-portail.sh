#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server — adresse du portail d'administration (affichée à chaque ouverture de session, console ou SSH).
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#   mcie-portail            adresses du portail et état du service
#   mcie-portail --court    une ligne
PORT=$(mcie-server --ports 2>/dev/null | awk 'NR==1{print $1}'); PORT=${PORT:-10990}
IPS=$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$')
if [ "${1:-}" = "--court" ]; then for ip in $IPS; do printf 'https://%s:%s ' "$ip" "$PORT"; done; echo; exit 0; fi
if systemctl is-active --quiet mcie-server-admin 2>/dev/null; then ETAT="en service"
elif [ -f /etc/systemd/system/multi-user.target.wants/mcie-premier-demarrage.service ]; then ETAT="installation en cours (sudo tail -f /var/log/mcie-installation.log)"
else ETAT="ARRÊTÉ (dépannage : sudo mcie-reparer)"; fi
echo "┌────────────────────────────────────────────────────────────────────┐"
echo "│  MCIE Server — portail d'administration                            │"
echo "└────────────────────────────────────────────────────────────────────┘"
if [ -n "$IPS" ]; then for ip in $IPS; do echo "   → https://$ip:$PORT"; done; else echo "   → aucune adresse IPv4 : vérifiez le réseau (ip -br a)"; fi
echo "   → https://$(hostname -f 2>/dev/null || hostname):$PORT  (si ce nom est connu de votre DNS)"
echo "   Identifiant : admin      Service : $ETAT"
mcie-server --mdp-defaut >/dev/null 2>&1 && echo "   Mot de passe initial : admin   (à changer à la première connexion)"
echo "   Configuration en console : sudo mcie-config   ·   modules : mcie-server --modules"
echo "   Diagnostic : sudo mcie-server --diagnostic   ·   réparation : sudo mcie-reparer"
echo
