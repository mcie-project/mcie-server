#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server — fin de l'installation Debian (preseed/late_command).
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
# Copie MCIE Server dans le système installé et programme son installation au premier démarrage
# (systemctl, apt et les services ne fonctionnent pas correctement dans le chroot de l'installateur).

SRC=/cdrom/mcie
T=/target
REP=/var/lib/mcie

APP=$(ls -d "$SRC"/mcie-server-* 2>/dev/null | head -n 1)
[ -n "$APP" ] || { echo "MCIE : application introuvable sur le support" >&2; exit 0; }

mkdir -p "$T/opt/mcie-installation"
cp -r "$APP" "$T/opt/mcie-installation/"
cp "$SRC/premier-demarrage.sh" "$T/opt/mcie-installation/premier-demarrage.sh"
cp "$SRC/bureau.sh" "$T/opt/mcie-installation/bureau.sh" 2>/dev/null
[ "$(cat "$REP/type" 2>/dev/null)" = bureau ] && touch "$T/opt/mcie-installation/bureau"
chmod 755 "$T/opt/mcie-installation/premier-demarrage.sh"

# Adresse du portail : commande « mcie-portail » + affichage à chaque ouverture de session (console et SSH)
mkdir -p "$T/usr/local/sbin" "$T/etc/update-motd.d"
cp "$APP/systeme/mcie-portail.sh" "$T/usr/local/sbin/mcie-portail" 2>/dev/null && chmod 755 "$T/usr/local/sbin/mcie-portail"
printf '#!/bin/sh\n[ -x /usr/local/sbin/mcie-portail ] && /usr/local/sbin/mcie-portail\n' > "$T/etc/update-motd.d/60-mcie-server"
chmod 755 "$T/etc/update-motd.d/60-mcie-server"

cp "$SRC/mcie-premier-demarrage.service" "$T/etc/systemd/system/mcie-premier-demarrage.service"
mkdir -p "$T/etc/systemd/system/multi-user.target.wants"
ln -sf /etc/systemd/system/mcie-premier-demarrage.service \
	"$T/etc/systemd/system/multi-user.target.wants/mcie-premier-demarrage.service"

# Réponses (root seul)
mkdir -p "$T/root/.mcie"
chmod 700 "$T/root/.mcie"
for f in domaine hostname profil applis mdp email_le; do
	[ -f "$REP/$f" ] && cp "$REP/$f" "$T/root/.mcie/$f"
done
chmod 600 "$T/root/.mcie/"* 2>/dev/null
rm -f "$REP/mdp"

# Guides sur le serveur
if [ -d "$SRC/guides" ]; then
	mkdir -p "$T/usr/share/doc/mcie-server"
	cp -r "$SRC/guides/." "$T/usr/share/doc/mcie-server/"
fi

# Message à l'écran de connexion
mkdir -p "$T/etc/issue.d"
cat > "$T/etc/issue.d/mcie-server.issue" <<'EOF'
MCIE Server : installation automatique en cours (premier démarrage).
Suivi : sudo tail -f /var/log/mcie-installation.log
Portail d'administration (quand l'installation sera finie) : https://\4:10990

EOF
exit 0
