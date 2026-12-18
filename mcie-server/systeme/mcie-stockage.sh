#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# =====================================================================
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#  MCIE Server — stockage sur carte SD / eMMC / clé (mémoire flash)
#  Installé par install.sh sous le nom : mcie-stockage (lancé automatiquement)
#
#    sudo mcie-stockage            réglages qui ménagent la mémoire flash et accélèrent la machine :
#                                  - noatime,commit=60 sur la partition racine ext4 (moins d'écritures)
#                                  - journal système limité à 200 Mo, écrit toutes les 5 min
#                                  - mémoire d'échange compressée en RAM (zram) au lieu de la carte, swappiness 10
#                                  - fstrim hebdomadaire
#    sudo mcie-stockage --etat     état
#    sudo mcie-stockage --retirer  retire les réglages (fstab d'origine remise)
#
#  Sur un SSD ou un disque classique, seuls le journal limité et fstrim sont appliqués.
# =====================================================================
set -u
[ "$(id -u)" = 0 ] || { echo "Lancez en administrateur : sudo mcie-stockage"; exit 1; }
JD=/etc/systemd/journald.conf.d/50-mcie-stockage.conf
SC=/etc/sysctl.d/50-mcie-stockage.conf
ZR=/etc/systemd/zram-generator.conf

racine() { findmnt -n -o SOURCE / 2>/dev/null | sed 's/\[.*//'; }
flash() {  # 0 si la racine est sur une carte SD / eMMC / clé USB
	src=$(racine); dev=$(lsblk -no PKNAME "$src" 2>/dev/null | head -n 1); [ -n "$dev" ] || dev=$(basename "$src")
	case "$dev" in mmcblk*) return 0 ;; esac
	[ "$(cat /sys/block/$dev/removable 2>/dev/null)" = 1 ] && return 0
	return 1
}

case "${1:-}" in
--etat)
	echo "Racine : $(racine) ($(flash && echo 'mémoire flash : carte SD / eMMC / clé' || echo 'SSD ou disque'))"
	echo "Options de montage : $(findmnt -n -o OPTIONS /)"
	echo "Mémoire d'échange :"; swapon --show 2>/dev/null | sed 's/^/  /'
	echo "Journal : $(journalctl --disk-usage 2>/dev/null)"
	echo "swappiness : $(cat /proc/sys/vm/swappiness)"
	echo "fstrim.timer : $(systemctl is-enabled fstrim.timer 2>/dev/null)"
	exit 0 ;;
--retirer)
	rm -f "$JD" "$SC" "$ZR"
	[ -f /etc/fstab.avant-mcie ] && cp /etc/fstab.avant-mcie /etc/fstab
	systemctl restart systemd-journald 2>/dev/null; sysctl --system >/dev/null 2>&1
	echo "Réglages de stockage retirés (redémarrez pour les options de montage et la mémoire d'échange)."
	exit 0 ;;
esac

# Journal : 200 Mo au plus, écritures groupées (toutes les machines)
mkdir -p "$(dirname "$JD")"
printf '# MCIE Server : journal limité, écritures groupées\n[Journal]\nSystemMaxUse=200M\nRuntimeMaxUse=50M\nCompress=yes\nSyncIntervalSec=5m\n' > "$JD"
systemctl restart systemd-journald 2>/dev/null
systemctl enable --now fstrim.timer >/dev/null 2>&1

if flash; then
	echo "Racine sur mémoire flash ($(racine)) : réglages pour carte SD / eMMC."
	# 1. noatime,commit=60 sur / (ext4)
	if [ "$(findmnt -n -o FSTYPE /)" = ext4 ] && ! awk '$2=="/"{print $4}' /etc/fstab | grep -q noatime; then
		[ -f /etc/fstab.avant-mcie ] || cp /etc/fstab /etc/fstab.avant-mcie
		awk 'BEGIN{OFS="\t"} $2=="/" && $1 !~ /^#/ {sub(/^defaults/, "defaults,noatime,commit=60", $4); if ($4 !~ /noatime/) $4=$4",noatime,commit=60"} {print}' /etc/fstab.avant-mcie > /etc/fstab.mcie \
			&& findmnt --verify --tab-file /etc/fstab.mcie >/dev/null 2>&1 && mv /etc/fstab.mcie /etc/fstab \
			&& mount -o remount,noatime,commit=60 / 2>/dev/null && echo "  / : noatime,commit=60 (copie : /etc/fstab.avant-mcie)" \
			|| { rm -f /etc/fstab.mcie; echo "  ATTENTION : fstab non modifiée (vérification refusée)."; }
	fi
	# 2. mémoire système : moins d'échanges, écritures différées
	printf '# MCIE Server : mémoire flash ménagée\nvm.swappiness=10\nvm.dirty_writeback_centisecs=1500\nvm.dirty_expire_centisecs=3000\nvm.vfs_cache_pressure=50\n' > "$SC"
	sysctl -p "$SC" >/dev/null 2>&1
	# 3. zram : échange compressé en mémoire vive (moitié de la RAM, 4 Go au plus)
	if ! dpkg -s systemd-zram-generator >/dev/null 2>&1; then
		DEBIAN_FRONTEND=noninteractive apt-get install -y -q systemd-zram-generator >/dev/null 2>&1 || echo "  zram : paquet systemd-zram-generator indisponible (réseau ?)"
	fi
	if dpkg -s systemd-zram-generator >/dev/null 2>&1; then
		printf '# MCIE Server : mémoire d\047échange compressée en RAM\n[zram0]\nzram-size = min(ram / 2, 4096)\ncompression-algorithm = zstd\nswap-priority = 100\n' > "$ZR"
		systemctl daemon-reload; systemctl start systemd-zram-setup@zram0.service 2>/dev/null
		echo "  zram : $(swapon --show=NAME,SIZE --noheadings 2>/dev/null | grep zram | tr '\n' ' ')"
	fi
else
	echo "Racine sur SSD ou disque : journal limité et fstrim seulement."
fi
echo "MCIE Server : stockage réglé (sudo mcie-stockage --etat)."
exit 0
