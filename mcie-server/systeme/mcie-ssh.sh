#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# =====================================================================
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#  MCIE Server — accès SSH complet (root compris)
#  Installé par install.sh sous le nom : mcie-ssh ; lancé par l'ISO au premier démarrage
#
#    sudo mcie-ssh                 SSH actif, connexion root autorisée (mot de passe), comptes
#                                  utilisateurs dans le groupe sudo (tous les droits)
#    sudo mcie-ssh --root off      root interdit en SSH (les comptes sudo restent)
#    sudo mcie-ssh --etat          état du service et des réglages
#
#  Protections laissées en place : fail2ban (prison sshd de Debian : bannissement après 5 échecs),
#  3 essais par connexion, 30 s pour s'identifier. N'ouvrez PAS le port 22 sur la box :
#  l'accès SSH est prévu depuis le réseau local (ou un VPN).
# =====================================================================
set -u
[ "$(id -u)" = 0 ] || { echo "Lancez en administrateur : sudo mcie-ssh"; exit 1; }
CONF=/etc/ssh/sshd_config.d/50-mcie.conf

etat() {
	echo "Service SSH : $(systemctl is-active ssh 2>/dev/null || echo absent) ($(systemctl is-enabled ssh 2>/dev/null || echo '-'))"
	sshd -T 2>/dev/null | grep -E '^(port|permitrootlogin|passwordauthentication|maxauthtries) ' | sed 's/^/  /'
	echo "Compte root : $(passwd -S root 2>/dev/null | awk '{print ($2=="P") ? "mot de passe défini" : "sans mot de passe (verrouillé)"}')"
	echo "Membres du groupe sudo : $(getent group sudo | cut -d: -f4)"
	command -v fail2ban-client >/dev/null && echo "fail2ban sshd : $(fail2ban-client status sshd 2>/dev/null | grep -c 'Status' | sed 's/1/actif/;s/0/inactif/')"
}

RACINE=yes
case "${1:-}" in
--etat) etat; exit 0 ;;
--root) [ "${2:-}" = off ] && RACINE=no ;;
esac

# 1. Serveur SSH et sudo installés
MANQUE=""
command -v sshd >/dev/null 2>&1 || [ -x /usr/sbin/sshd ] || MANQUE="$MANQUE openssh-server"
command -v sudo >/dev/null 2>&1 || MANQUE="$MANQUE sudo"
if [ -n "$MANQUE" ]; then
	echo "Installation de :$MANQUE"
	DEBIAN_FRONTEND=noninteractive apt-get install -y -q $MANQUE >/dev/null 2>&1 || echo "ATTENTION : installation impossible (réseau ?) :$MANQUE"
fi

# 2. Réglages SSH
mkdir -p /etc/ssh/sshd_config.d
if [ "$RACINE" = yes ]; then R='yes'; else R='prohibit-password'; fi
cat > "$CONF" <<EOF
# MCIE Server : accès SSH (sudo mcie-ssh --root on|off)
PermitRootLogin $R
PasswordAuthentication yes
KbdInteractiveAuthentication no
PubkeyAuthentication yes
MaxAuthTries 3
LoginGraceTime 30
ClientAliveInterval 300
ClientAliveCountMax 2
EOF
chmod 644 "$CONF"
if /usr/sbin/sshd -t 2>/tmp/mcie-sshd.err; then
	systemctl enable ssh >/dev/null 2>&1
	systemctl restart ssh 2>/dev/null || systemctl restart sshd 2>/dev/null
else
	echo "ERREUR : configuration SSH refusée, réglage MCIE retiré :"; cat /tmp/mcie-sshd.err
	rm -f "$CONF"; systemctl restart ssh 2>/dev/null
fi
rm -f /tmp/mcie-sshd.err

# 3. Tous les droits pour les comptes utilisateurs (UID 1000 et plus) : groupe sudo
getent passwd | awk -F: '$3 >= 1000 && $3 < 60000 && $7 !~ /(nologin|false)$/ {print $1}' | while read -r u; do
	id -nG "$u" | grep -qw sudo || { usermod -aG sudo "$u" && echo "Compte $u ajouté au groupe sudo (tous les droits)."; }
done

# 4. Compte root
if [ "$RACINE" = yes ] && [ "$(passwd -S root 2>/dev/null | awk '{print $2}')" != P ]; then
	echo "ATTENTION : root n'a pas de mot de passe (laissé vide pendant l'installation) : connexion root impossible."
	echo "            Définissez-le avec : sudo passwd root"
fi
P=$(sshd -T 2>/dev/null | awk '$1=="port"{print $2; exit}')
echo "SSH : port ${P:-22}, root $( [ "$RACINE" = yes ] && echo autorisé || echo interdit ), comptes sudo : tous les droits."
echo "Connexion : ssh root@$(hostname -I 2>/dev/null | awk '{print $1}')   (depuis le réseau local ; ne pas ouvrir le port 22 sur la box)"
exit 0
