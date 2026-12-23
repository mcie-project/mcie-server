#!/bin/sh
# Installe l'agent MCIE Supervision sur Linux (systemd et Python 3 nécessaires).
#   sudo sh installer-agent.sh https://SERVEUR:10970 JETON [EMPREINTE]
set -eu
[ "$(id -u)" = 0 ] || { echo "Lancez : sudo sh installer-agent.sh …"; exit 1; }
[ $# -ge 2 ] || { echo "Usage : sudo sh installer-agent.sh https://SERVEUR:10970 JETON [EMPREINTE]"; exit 1; }
command -v python3 >/dev/null || { echo "Python 3 est nécessaire (sudo apt install python3)."; exit 1; }
ICI=$(cd "$(dirname "$0")" && pwd)
[ -f "$ICI/mcie-agent.py" ] || { echo "mcie-agent.py doit être dans le même dossier."; exit 1; }
install -m 755 "$ICI/mcie-agent.py" /usr/local/bin/mcie-agent
umask 077
printf 'SERVEUR=%s\nJETON=%s\nEMPREINTE=%s\n' "$1" "$2" "${3:-}" > /etc/mcie-agent.conf
umask 022
id mcie-agent >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin mcie-agent
chown root:mcie-agent /etc/mcie-agent.conf; chmod 640 /etc/mcie-agent.conf
cat > /etc/systemd/system/mcie-agent.service <<EOF
[Unit]
Description=Agent MCIE Supervision
After=network-online.target

[Service]
Type=oneshot
User=mcie-agent
ExecStart=/usr/bin/python3 /usr/local/bin/mcie-agent
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=yes
EOF
cat > /etc/systemd/system/mcie-agent.timer <<EOF
[Unit]
Description=Agent MCIE Supervision, chaque minute

[Timer]
OnBootSec=30
OnUnitActiveSec=60
AccuracySec=5

[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
echo "Premier envoi :"
runuser -u mcie-agent -- python3 /usr/local/bin/mcie-agent
systemctl enable --now mcie-agent.timer
echo "Agent installé. Suivi : journalctl -u mcie-agent"
