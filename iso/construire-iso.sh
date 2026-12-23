#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Fabrique l'ISO « MCIE Server » (Debian 13 net install + MCIE Server) à partir de l'ISO officielle.
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#
#   sudo apt-get install xorriso cpio gzip
#   sh construire-iso.sh debian-13.x.y-amd64-netinst.iso [sortie.iso]
#
# Fonctionne sur Debian, Ubuntu, WSL… Le démarrage BIOS ET UEFI de l'ISO d'origine est conservé tel quel
# (xorriso « -boot_image any replay »). L'ISO obtenue se copie sur clé USB comme l'ISO officielle
# (Rufus en mode « DD », balenaEtcher, Ventoy, ou « dd if=… of=/dev/sdX bs=4M »).
set -eu

ICI="$(cd "$(dirname "$0")" && pwd)"
BUREAU=""
if [ "${1:-}" = "--bureau" ]; then BUREAU=1; shift; fi
ORIG="${1:-}"
[ -n "$ORIG" ] && [ -f "$ORIG" ] || { echo "Usage : sh $0 [--bureau] debian-13.x.y-amd64-netinst.iso [sortie.iso]"; echo "  Le menu de démarrage propose : MCIE Server serveur (ligne de commande) ou bureau graphique Xfce."; echo "  --bureau : « bureau graphique » proposé par défaut (au lieu de « serveur »)"; exit 1; }
for c in xorriso cpio gzip md5sum; do
	command -v "$c" >/dev/null || { echo "Commande manquante : $c (apt-get install xorriso cpio gzip)"; exit 1; }
done
# Application : dossier mcie/mcie-server-X.Y.Z du kit, sinon dépôt GitHub (../mcie-server)
APP=$(ls -d "$ICI"/mcie/mcie-server-* 2>/dev/null | head -n 1)
if [ -z "$APP" ] && [ -f "$ICI/../mcie-server/mcserver/core.py" ]; then APP="$(cd "$ICI/../mcie-server" && pwd)"; fi
[ -n "$APP" ] && [ -f "$APP/mcserver/core.py" ] || { echo "Application introuvable (mcie/mcie-server-*/ ou ../mcie-server)."; exit 1; }
GUIDES=""
for g in "$ICI/guides" "$ICI/../docs/pdf"; do [ -d "$g" ] && { GUIDES="$g"; break; }; done
VERSION=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" "$APP/mcserver/core.py")
SORTIE="${2:-mcie-server-$VERSION-debian-13-amd64-netinst${BUREAU:+-bureau}.iso}"

TRAV=$(mktemp -d)
trap 'chmod -R u+w "$TRAV" 2>/dev/null; rm -rf "$TRAV"' EXIT
ISO="$TRAV/iso"

echo "== MCIE Server — kit ISO $VERSION (révision 1 : menu de démarrage MCIE BIOS + UEFI avec thème GRUB, entrées serveur / bureau, profils de modules, premier démarrage automatique)"
echo "== Extraction de $ORIG"
xorriso -osirrox on -indev "$ORIG" -extract / "$ISO" 2>/dev/null
chmod -R u+w "$ISO"
[ -d "$ISO/install.amd" ] || { echo "Ce n'est pas une ISO Debian amd64 (dossier install.amd absent)."; exit 1; }
grep -qs "13" "$ISO/.disk/info" || echo "Attention : $(cat "$ISO/.disk/info" 2>/dev/null) — prévu pour Debian 13."

echo "== preseed.cfg ajouté aux initrd"
mkdir -p "$TRAV/pre"
cp "$ICI/preseed.cfg" "$TRAV/pre/preseed.cfg"
# Type d'installation (serveur ou bureau Xfce) : demandé par l'installateur (questions.sh), qui ajuste tasksel et pkgsel.
[ -n "$BUREAU" ] && echo "   « bureau graphique » proposé par défaut (--bureau)"
N=0
for rd in "$ISO"/install.amd/initrd.gz "$ISO"/install.amd/*/initrd.gz; do
	[ -f "$rd" ] || continue
	# Une archive cpio supplémentaire, concaténée à l'initrd : le noyau les fusionne au démarrage.
	(cd "$TRAV/pre" && echo preseed.cfg | cpio -H newc -o --quiet | gzip -9) >> "$rd"
	N=$((N + 1)); echo "   ${rd#$ISO}"
done
[ "$N" -gt 0 ] || { echo "Aucun initrd.gz trouvé."; exit 1; }

# Bandeau MCIE Server en haut de l'installateur graphique (remplace le bandeau Debian dans l'initrd « gtk »)
TH="$ICI/mcie/theme"
if [ -f "$TH/bandeau-installateur.png" ] && [ -f "$ISO/install.amd/gtk/initrd.gz" ]; then
	mkdir -p "$TRAV/bandeau/usr/share/graphics"
	for n in logo_debian.png logo_debian_dark.png logo_installer.png logo_installer_dark.png; do
		cp "$TH/bandeau-installateur.png" "$TRAV/bandeau/usr/share/graphics/$n"
	done
	(cd "$TRAV/bandeau" && find usr | cpio -H newc -o --quiet | gzip -9) >> "$ISO/install.amd/gtk/initrd.gz"
	echo "   bandeau MCIE Server ajouté à l'installateur graphique"
fi

echo "== MCIE Server $VERSION copié dans /mcie"
rm -rf "$ISO/mcie"
mkdir -p "$ISO/mcie/mcie-server-$VERSION"
for f in mcserver install.sh mcie-server-admin.service LISEZ-MOI.md bureau systeme guides applis-mcie; do
	[ -e "$APP/$f" ] && cp -r "$APP/$f" "$ISO/mcie/mcie-server-$VERSION/"
done
find "$ISO/mcie" -name __pycache__ -type d -prune -exec rm -rf {} +
for f in questions.sh late.sh premier-demarrage.sh bureau.sh mcie-premier-demarrage.service mcie.templates; do
	cp "$ICI/mcie/$f" "$ISO/mcie/$f"
done
cp "$TRAV/pre/preseed.cfg" "$ISO/mcie/preseed.cfg"
[ -n "$BUREAU" ] && date '+%F' > "$ISO/mcie/bureau"
if [ -f "$ICI/reponses.cfg" ]; then
	cp "$ICI/reponses.cfg" "$ISO/mcie/reponses.cfg"
	if grep -q '^MDP_ADMIN=..*' "$ICI/reponses.cfg"; then
		echo "   ATTENTION : reponses.cfg inclus avec MDP_ADMIN (mot de passe EN CLAIR sur l'ISO) : ne diffusez pas cette ISO."
	else
		echo "   reponses.cfg inclus (installation sans questions ; compte admin / admin, à changer à la première connexion)"
	fi
fi
if [ -n "$GUIDES" ]; then
	mkdir -p "$ISO/mcie/guides" "$ISO/mcie/mcie-server-$VERSION/guides"
	cp "$GUIDES"/*.pdf "$ISO/mcie/guides/" 2>/dev/null || true
	cp "$GUIDES"/*.pdf "$ISO/mcie/mcie-server-$VERSION/guides/" 2>/dev/null || true
	echo "   guides PDF : $(ls "$ISO/mcie/guides" | wc -l)"
fi

echo "== Menus de démarrage"
sh "$ICI/menu-demarrage.sh" "$ISO" "$TH" "MCIE Server $VERSION - Debian 13"
printf 'MCIE Server %s (net install) — %s\n' "$VERSION" "$(date +%Y-%m-%d)" > "$ISO/mcie/LISEZ-MOI.txt"

echo "== Sommes de contrôle (md5sum.txt)"
(cd "$ISO" && find . -type f ! -name md5sum.txt ! -path './isolinux/*' ! -name 'boot.cat' -print0 \
	| sort -z | xargs -0 md5sum > md5sum.txt)

echo "== Construction de $SORTIE (BIOS + UEFI, image hybride USB)"
rm -f "$SORTIE"
JOURNAL="$TRAV/xorriso.log"
: > "$JOURNAL"

# Méthode 1 (documentée par Debian, wiki RepackBootableISO) : on relit les options d'amorçage de l'ISO d'origine
# (MBR hybride, GPT, partition EFI éventuellement ajoutée, El Torito BIOS + UEFI) et on reconstruit avec xorriso -as mkisofs.
# shellcheck disable=SC2120
methode_mkisofs() {
	xorriso -indev "$ORIG" -report_el_torito as_mkisofs 2>>"$JOURNAL" \
		| grep -v -e '^-V ' -e '^--modification-date' > "$TRAV/options" || return 1
	[ -s "$TRAV/options" ] || return 1
	echo "   options d'amorçage relues : $(wc -l < "$TRAV/options") lignes" >>"$JOURNAL"
	eval "set -- $(tr '\n' ' ' < "$TRAV/options")"
	xorriso -as mkisofs -r -J -joliet-long -V "MCIE_SRV_DEB13" -o "$SORTIE" "$@" "$ISO" >>"$JOURNAL" 2>&1
}

# Méthode 2 : recette « classique » (compatible avec les anciennes versions de xorriso) : secteur MBR isohybrid
# (432 premiers octets de l'ISO d'origine) + image EFI, prise dans l'arborescence ou extraite de la partition EFI ajoutée.
methode_classique() {
	dd if="$ORIG" of="$TRAV/isohdpfx.bin" bs=432 count=1 2>>"$JOURNAL" || return 1
	EFI=boot/grub/efi.img
	if [ ! -f "$ISO/$EFI" ]; then
		# Partition EFI ajoutée après le système de fichiers : « -append_partition 2 … --interval:local_fs:DÉBUTd-FINd:: »
		LIGNE=$(xorriso -indev "$ORIG" -report_el_torito as_mkisofs 2>/dev/null | grep '^-append_partition' | head -n 1)
		DEB=$(echo "$LIGNE" | sed -n 's/.*interval:local_fs:\([0-9]*\)d-\([0-9]*\)d.*/\1/p')
		FIN=$(echo "$LIGNE" | sed -n 's/.*interval:local_fs:\([0-9]*\)d-\([0-9]*\)d.*/\2/p')
		[ -n "$DEB" ] && [ -n "$FIN" ] || { echo "méthode 2 : image EFI introuvable" >>"$JOURNAL"; return 1; }
		mkdir -p "$ISO/boot/grub"
		dd if="$ORIG" of="$ISO/$EFI" bs=512 skip="$DEB" count=$((FIN - DEB + 1)) 2>>"$JOURNAL" || return 1
		echo "méthode 2 : image EFI extraite (secteurs $DEB à $FIN)" >>"$JOURNAL"
	fi
	rm -f "$ISO/isolinux/boot.cat"
	xorriso -as mkisofs -r -J -joliet-long -V "MCIE_SRV_DEB13" -o "$SORTIE" \
		-isohybrid-mbr "$TRAV/isohdpfx.bin" \
		-c isolinux/boot.cat -b isolinux/isolinux.bin -no-emul-boot -boot-load-size 4 -boot-info-table \
		-eltorito-alt-boot -e "$EFI" -no-emul-boot -isohybrid-gpt-basdat \
		"$ISO" >>"$JOURNAL" 2>&1
}

# Méthode 3 (dernier recours) : modification de l'ISO d'origine, seuls les fichiers modifiés ou ajoutés sont remplacés.
methode_replay() {
	set -- -indev "$ORIG" -outdev "$SORTIE" -volid "MCIE_SRV_DEB13" -map "$ISO/mcie" /mcie -map "$ISO/md5sum.txt" /md5sum.txt
	for rd in "$ISO"/install.amd/initrd.gz "$ISO"/install.amd/*/initrd.gz; do
		[ -f "$rd" ] && set -- "$@" -map "$rd" "${rd#"$ISO"}"
	done
	for f in "$ISO"/isolinux/*.cfg "$ISO/isolinux/splash.png" "$ISO/boot/grub/grub.cfg" "$ISO/boot/grub/mcie-fond.png" "$ISO"/boot/grub/theme/*; do
		[ -f "$f" ] && set -- "$@" -map "$f" "${f#"$ISO"}"
	done
	[ -d "$ISO/boot/grub/theme/mcie" ] && set -- "$@" -map "$ISO/boot/grub/theme/mcie" /boot/grub/theme/mcie
	xorriso "$@" -boot_image any replay >>"$JOURNAL" 2>&1
}

# MCIE_METHODE=1, 2 ou 3 force une méthode (dépannage) ; par défaut : 1, puis 2, puis 3.
OK=""
for m in ${MCIE_METHODE:-1 2 3}; do
	rm -f "$SORTIE"
	echo "===== méthode $m" >>"$JOURNAL"
	case $m in
		1) NOM="xorriso -as mkisofs, options relues dans l'ISO d'origine"; methode_mkisofs || true ;;
		2) NOM="recette classique, MBR isohybrid + efi.img"; methode_classique || true ;;
		3) NOM="-boot_image any replay"; methode_replay || true ;;
		*) echo "MCIE_METHODE inconnue : $m"; exit 1 ;;
	esac
	if [ -s "$SORTIE" ] && [ "$(xorriso -indev "$SORTIE" -report_el_torito plain 2>/dev/null | grep -c 'El Torito boot img')" -ge 2 ]; then
		OK=1; echo "   méthode $m réussie : $NOM"; break
	fi
	echo "   méthode $m impossible ($NOM) : $(sed -n "/===== méthode $m/,\$p" "$JOURNAL" | grep -E 'FAILURE|SORRY|FATAL' | grep -v 'return_with' | tail -n 1)"
done
if [ -z "$OK" ]; then
	rm -f "$SORTIE"
	cp "$JOURNAL" "$SORTIE.log"
	{ echo "----- xorriso : $(xorriso -version 2>/dev/null | head -n 1)"; echo "----- options d'amorçage de l'ISO d'origine :"
	  xorriso -indev "$ORIG" -report_el_torito as_mkisofs 2>/dev/null; } | tee -a "$SORTIE.log"
	echo "ERREUR : aucune méthode n'a pu créer l'ISO. Journal complet : $SORTIE.log"
	exit 1
fi

# Contrôle : deux images d'amorçage (BIOS + UEFI) dans l'ISO produite
NB=$(xorriso -indev "$SORTIE" -report_el_torito plain 2>/dev/null | grep -c 'El Torito boot img')
echo "   images d'amorçage : $NB (attendu : 2, BIOS + UEFI)"
[ -s "$SORTIE" ] || { echo "ERREUR (révision 6) : ISO vide."; exit 1; }
sha256sum "$SORTIE" > "$SORTIE.sha256"
echo
echo "ISO prête : $SORTIE ($(du -h "$SORTIE" | cut -f1))"
cat "$SORTIE.sha256"
