#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server — rapport complet à joindre à un signalement (aucun mot de passe, clé ni jeton).
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#   sudo mcie-rapport        écrit /root/mcie-rapport-NOM-DATE.txt
set -u
[ "$(id -u)" = 0 ] || { echo "Lancez en administrateur : sudo mcie-rapport"; exit 1; }
F="/root/mcie-rapport-$(hostname -s)-$(date +%Y%m%d-%H%M).txt"
cmd() { echo; echo "===== $1"; sh -c "$2" 2>&1 | head -n 200; }
{
	echo "MCIE Server — rapport du $(date '+%F %T')"
	cmd "Système" "cat /etc/os-release | head -4; uname -a; uptime"
	cmd "Version" "mcie-server --version"
	cmd "Modules" "mcie-server --modules"
	cmd "Diagnostic" "mcie-server --diagnostic"
	cmd "Réseau" "ip -br address; ip route; cat /etc/resolv.conf"
	cmd "Configuration (sans secrets)" "python3 - <<'PY'
import json, re
c = json.load(open('/etc/mcie-server/config.json'))
c.pop('admins', None)
def nettoyer(o):
    if isinstance(o, dict):
        return {k: ('***' if re.search(r'mdp|pass|cle|secret|totp|hash', k) and v else nettoyer(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [nettoyer(x) for x in o]
    return o
print(json.dumps(nettoyer(c), ensure_ascii=False, indent=1)[:12000])
PY"
	cmd "Pare-feu" "nft list ruleset | grep -v 'elements = ' | head -n 150"
	cmd "Services en échec" "systemctl --failed --no-legend"
	cmd "Journal du portail" "journalctl -u mcie-server-admin -n 60 --no-pager | sed -E 's/(mdp|password)=[^ ]*/\1=***/g'"
	cmd "Erreurs récentes" "journalctl -p err -n 60 --no-pager"
	cmd "Disques" "df -h -x tmpfs -x devtmpfs; lsblk"
	cmd "Sauvegarde" "cat /var/lib/mcie-server/sauvegarde.etat 2>/dev/null; tail -n 20 /var/log/mcie-sauvegarde.log 2>/dev/null"
	cmd "Installation par l'ISO" "tail -n 60 /var/log/mcie-installation.log 2>/dev/null"
} > "$F" 2>&1
chmod 600 "$F"
echo "Rapport écrit : $F"
echo "Joignez-le à https://github.com/mcie-project/mcie-server/issues (il ne contient aucun mot de passe)."
