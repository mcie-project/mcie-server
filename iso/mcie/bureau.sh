#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# MCIE Server — variante « bureau » de l'ISO (Xfce + Firefox ESR).
# Projet MCIE Server pour Debian 13 — https://github.com/mcie-project/mcie-server
#   sh bureau.sh certificat [NOM-COMPLET]   avant install.sh : autorité locale MCIE + certificat du serveur
#   sh bureau.sh bureau                     après install.sh : Firefox ouvre le portail, sans alerte de certificat
set -u

CONF=/etc/mcie-server
SSL=/etc/ssl/mcie-server
PARTAGE=/usr/local/share/mcie-server
CA_CRT="$PARTAGE/mcie-server-ca.crt"

certificat() {
	HOTE="${1:-}"
	[ -f "$SSL/serveur.crt" ] && [ -f "$SSL/serveur.key" ] && { echo "Certificat déjà présent : conservé."; return 0; }
	mkdir -p "$CONF/ca" "$SSL" "$PARTAGE"
	chmod 700 "$CONF" "$CONF/ca"
	NOM=$(hostname -f 2>/dev/null || hostname)
	COURT=$(hostname -s 2>/dev/null || hostname)
	SAN="DNS:localhost,IP:127.0.0.1"
	for n in "$COURT" "$NOM" "$HOTE"; do
		[ -n "$n" ] && case ",$SAN," in *",DNS:$n,"*) ;; *) SAN="$SAN,DNS:$n" ;; esac
	done
	for ip in $(hostname -I 2>/dev/null); do
		case "$ip" in *:*) ;; *) SAN="$SAN,IP:$ip" ;; esac
	done
	T=$(mktemp -d)
	openssl req -x509 -newkey rsa:3072 -nodes -days 3650 -sha256 -subj "/CN=Autorite locale MCIE Server ($COURT)" \
		-addext "basicConstraints=critical,CA:TRUE,pathlen:0" -addext "keyUsage=critical,keyCertSign,cRLSign" \
		-keyout "$CONF/ca/ca.key" -out "$CONF/ca/ca.crt" 2>/dev/null || { rm -rf "$T"; return 1; }
	chmod 600 "$CONF/ca/ca.key"
	openssl req -new -newkey rsa:3072 -nodes -subj "/CN=${HOTE:-$NOM}" -keyout "$T/s.key" -out "$T/s.csr" 2>/dev/null || { rm -rf "$T"; return 1; }
	printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=%s\n' "$SAN" > "$T/ext.cnf"
	openssl x509 -req -in "$T/s.csr" -CA "$CONF/ca/ca.crt" -CAkey "$CONF/ca/ca.key" -CAcreateserial -days 825 -sha256 \
		-extfile "$T/ext.cnf" -out "$T/s.crt" 2>/dev/null || { rm -rf "$T"; return 1; }
	install -m 644 "$T/s.crt" "$SSL/serveur.crt"
	install -m 600 "$T/s.key" "$SSL/serveur.key"
	install -m 644 "$CONF/ca/ca.crt" "$CA_CRT"
	if [ -d /usr/local/share/ca-certificates ]; then
		install -m 644 "$CA_CRT" /usr/local/share/ca-certificates/mcie-server-ca.crt
		update-ca-certificates >/dev/null 2>&1 || true
	fi
	rm -rf "$T"
	echo "Autorité locale MCIE Server créée ($CA_CRT) ; certificat pour : $SAN"
}

bureau() {
	PORT=$(mcie-server --ports 2>/dev/null | awk 'NR==1{print $1}'); PORT=${PORT:-10990}
	NOM=$(hostname -f 2>/dev/null || true)
	case "$NOM" in *.*) ;; *) NOM=localhost ;; esac
	URL="https://$NOM:$PORT"
	CERTS=""
	[ -f "$CA_CRT" ] && CERTS="\"Certificates\": { \"Install\": [\"$CA_CRT\"] },"
	POL=$(cat <<EOF
{
  "policies": {
    $CERTS
    "Homepage": { "URL": "$URL", "StartPage": "homepage", "Locked": false },
    "OverrideFirstRunPage": "",
    "OverridePostUpdatePage": "",
    "DisableTelemetry": true,
    "DisableFirefoxStudies": true,
    "NoDefaultBookmarks": true,
    "DisplayBookmarksToolbar": "always",
    "ManagedBookmarks": [
      { "toplevel_name": "MCIE Server" },
      { "url": "$URL", "name": "MCIE Server Administration" },
      { "url": "$URL/utilisateurs", "name": "Utilisateurs et groupes" },
      { "url": "$URL/centre", "name": "Centre logiciel" },
      { "url": "$URL/diagnostic", "name": "Diagnostic" },
      { "url": "file:///usr/share/doc/mcie-server/", "name": "Guides MCIE Server (PDF)" }
    ]
  }
}
EOF
)
	for d in /etc/firefox/policies /etc/firefox-esr/policies /usr/lib/firefox-esr/distribution; do
		mkdir -p "$d"
		printf '%s\n' "$POL" > "$d/policies.json"
		chmod 644 "$d/policies.json"
	done
	if [ -x /usr/local/sbin/mcie-bureau ]; then
		/usr/local/sbin/mcie-bureau
		[ -x /usr/local/sbin/mcie-langue ] && /usr/local/sbin/mcie-langue
	else
		echo "mcie-bureau absent : menu et fond d'écran non installés (sudo sh install.sh, puis sudo mcie-bureau)."
	fi
	mkdir -p /etc/xdg/autostart
	sed -e 's/^Categories=.*$//' /usr/share/applications/mcies-admin.desktop 2>/dev/null > /etc/xdg/autostart/mcies-admin.desktop \
		&& printf 'X-GNOME-Autostart-enabled=true\n' >> /etc/xdg/autostart/mcies-admin.desktop
	# Réseau : NetworkManager gère la carte réglée en DHCP par l'installateur (réglage graphique possible)
	if command -v nmcli >/dev/null 2>&1 && grep -Eq '^[[:space:]]*iface[[:space:]]+[^l][^[:space:]]*[[:space:]]+inet[[:space:]]+dhcp' /etc/network/interfaces 2>/dev/null; then
		cp /etc/network/interfaces /etc/network/interfaces.avant-mcie
		sed -i -E '/^[[:space:]]*(allow-hotplug|auto)[[:space:]]+[^l]/s/^/# (NetworkManager) /; /^[[:space:]]*iface[[:space:]]+[^l][^[:space:]]*[[:space:]]+inet6?[[:space:]]+(dhcp|auto)/s/^/# (NetworkManager) /' /etc/network/interfaces
		echo "Réseau : carte DHCP confiée à NetworkManager (copie : /etc/network/interfaces.avant-mcie)."
	fi
	echo "Bureau : Firefox ouvre $URL à l'ouverture de session ; menu Applications › MCIE Server ; fond d'écran MCIE Server."
}

case "${1:-}" in
	certificat) certificat "${2:-}" ;;
	bureau) bureau ;;
	*) echo "Usage : sh $0 certificat [NOM-COMPLET] | bureau"; exit 1 ;;
esac
