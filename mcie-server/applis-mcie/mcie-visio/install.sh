#!/usr/bin/env bash
# ============================================================================
#  MCIE Visio — installation / mise à jour sur Debian 13 (Trixie)
#  https://github.com/mcie-project/mcie-visio
#
#  sudo sh install.sh                                   # installation ou mise à jour
#  sudo sh install.sh --organisation "Martins & Cie"    # nom affiché dans le portail
#  sudo sh install.sh --demo                            # avec des données d'exemple (base vide seulement)
#  sudo sh install.sh --port 10950                      # autre port HTTPS
#  sudo sh install.sh --http                            # sans TLS, sur 127.0.0.1 (derrière un proxy inverse)
#  sudo sh install.sh --ip-publique 203.0.113.10   derrière une box : adresse publique, pour les participants extérieurs
#
#  Relancer le script met toujours à jour une installation existante
#  (réglages, comptes et données conservés, sauvegarde faite avant).
# ============================================================================
[ -n "${BASH_VERSION:-}" ] || exec bash "$0" "$@"   # « sudo sh install.sh » fonctionne aussi
set -euo pipefail

PRODUCT="MCIE Visio"
VERSION="1.0.0"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR=/opt/mcie-visio
CONF_DIR=/etc/mcie-visio
DATA_DIR=/var/lib/mcie-visio
APP_USER=mcie-visio
SERVICE=mcie-visio

IPPUB=""; PORT=""; HTTP=0; ORG=""; DEMO=0; PW_STDIN=0; ASSUME_YES=0
usage() { sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit 0; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --port) PORT="${2:-}"; shift ;;
    --http) HTTP=1 ;;
    --organisation) ORG="${2:-}"; shift ;;
    --demo) DEMO=1 ;;
    --ip-publique) IPPUB="${2:-}"; shift ;;
    --password-stdin) PW_STDIN=1 ;;
    -y|--yes) ASSUME_YES=1 ;;
    -h|--help) usage ;;
    *) echo "Option inconnue : $1"; usage ;;
  esac
  shift
done

c_ok=$'\e[32m'; c_warn=$'\e[33m'; c_err=$'\e[31m'; c_b=$'\e[1m'; c_0=$'\e[0m'
say()  { echo "${c_b}==>${c_0} $*"; }
ok()   { echo "  ${c_ok}✔${c_0} $*"; }
warn() { echo "  ${c_warn}⚠${c_0} $*"; }
die()  { echo "  ${c_err}✖ $*${c_0}" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "Lancez ce script en root : sudo sh install.sh"
read -r OS_ID OS_VER < <(. /etc/os-release; echo "${ID:-?} ${VERSION_ID:-?}")
if [[ "$OS_ID" != "debian" || "$OS_VER" != "13" ]]; then
  warn "Système détecté : $(. /etc/os-release; echo "${PRETTY_NAME:-inconnu}"). Ce projet est prévu pour Debian 13."
  [[ $ASSUME_YES -eq 1 ]] || { read -rp "  Continuer quand même ? [o/N] " r; [[ "$r" =~ ^[oOyY]$ ]] || exit 1; }
fi
UPDATE=0; [[ -f $CONF_DIR/app.json ]] && UPDATE=1
if [[ -z $PORT ]]; then
  PORT=$(sed -n 's/.*"port": *\([0-9]*\).*/\1/p' "$CONF_DIR/app.json" 2>/dev/null || true); PORT=${PORT:-10950}
fi
[[ "$PORT" =~ ^[0-9]+$ ]] && (( PORT >= 1024 && PORT <= 65535 )) || die "Port invalide : $PORT (1024 à 65535)"
[[ $UPDATE -eq 1 ]] && grep -q '"https": false' "$CONF_DIR/app.json" && HTTP=1

RAM_MB=$(awk '/MemTotal/{printf "%d", $2/1024}' /proc/meminfo)
DISK_FREE=$(df -BG --output=avail / | tail -1 | tr -dc '0-9')
echo
echo "${c_b}══════════════════════════════════════════════════════════════${c_0}"
echo "${c_b}   $PRODUCT $VERSION — $([[ $UPDATE -eq 1 ]] && echo "mise à jour" || echo "installation") sur Debian 13${c_0}"
echo "${c_b}══════════════════════════════════════════════════════════════${c_0}"
echo
echo "  Mémoire : $RAM_MB Mo (512 Mo minimum, 1 Go conseillé)"
echo "  Disque  : ${DISK_FREE:-?} Go libres (5 Go minimum, plus vos fichiers)"
echo "  Portail : http$([[ $HTTP -eq 1 ]] || echo s)://<adresse-ip>:$PORT"
echo
(( RAM_MB < 480 )) && warn "Mémoire très juste pour ce serveur."
(( ${DISK_FREE:-9} < 2 )) && die "Espace disque insuffisant."
if [[ $ASSUME_YES -eq 0 ]]; then
  read -rp "  Poursuivre ? [O/n] " r; [[ -z "$r" || "$r" =~ ^[oOyY]$ ]] || exit 1
fi

# ---------------------------------------------------------------------------
say "Paquets de base"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 openssl ca-certificates ldap-utils iproute2 tzdata coturn >/dev/null
ok "python3, openssl, ldap-utils"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || die "Python 3.11 ou plus récent est nécessaire."

say "Compte système et dossiers"
id "$APP_USER" &>/dev/null || useradd --system --home-dir "$DATA_DIR" --no-create-home --shell /usr/sbin/nologin "$APP_USER"
install -d -m 750 -o "$APP_USER" -g "$APP_USER" "$DATA_DIR"
install -d -m 750 -o root -g "$APP_USER" "$CONF_DIR" "$CONF_DIR/tls"
ok "utilisateur $APP_USER (sans connexion possible)"

itsm() { (cd "$APP_DIR" && runuser -u "$APP_USER" -- env MCIE_CONF="$CONF_DIR/app.json" MCIE_DATA="$DATA_DIR" python3 -m mcsocle "$@"); }

if [[ $UPDATE -eq 1 && -f $DATA_DIR/app.db && -d $APP_DIR/mcsocle ]]; then
  say "Sauvegarde avant la mise à jour"
  itsm sauvegarder && ok "faite" || die "Sauvegarde impossible : mise à jour annulée, rien n'a été modifié."
  systemctl stop $SERVICE 2>/dev/null || true
fi

say "Application"
install -d "$APP_DIR"
rm -rf "$APP_DIR/mcsocle" "$APP_DIR/appli" "$APP_DIR/web" "$APP_DIR/agents"
cp -r "$SRC/mcsocle" "$SRC/appli" "$SRC/web" "$APP_DIR/"
[[ -d $SRC/agents ]] && cp -r "$SRC/agents" "$APP_DIR/" || true
find "$APP_DIR" -name '__pycache__' -prune -exec rm -rf {} +
chown -R root:root "$APP_DIR"; chmod -R u=rwX,go=rX "$APP_DIR"
echo "$VERSION" > "$APP_DIR/VERSION"
python3 -m compileall -q "$APP_DIR/mcsocle" "$APP_DIR/appli" || true
ok "installée dans $APP_DIR"

IP=$(hostname -I 2>/dev/null | awk '{print $1}')
if [[ $HTTP -eq 0 && ! -s $CONF_DIR/tls/app.crt ]]; then
  say "Certificat TLS"
  NOM=$(hostname -f 2>/dev/null || hostname); COURT=$(hostname)
  SAN="DNS:$COURT,DNS:localhost,IP:127.0.0.1"
  [[ "$NOM" != "$COURT" ]] && SAN="DNS:$NOM,$SAN"
  for a in $(hostname -I 2>/dev/null); do [[ "$a" == fe80* ]] || SAN="$SAN,IP:$a"; done
  openssl req -x509 -newkey rsa:3072 -nodes -sha256 -days 3650 -subj "/CN=${NOM:0:63}/O=MCIE Visio" \
    -addext "subjectAltName=$SAN" -keyout "$CONF_DIR/tls/app.key" -out "$CONF_DIR/tls/app.crt" 2>/dev/null || die "Création du certificat impossible."
  ok "certificat créé pour ${NOM} ${IP:+et $IP}"
fi
if [[ -f $CONF_DIR/tls/app.key ]]; then
  chown root:"$APP_USER" "$CONF_DIR"/tls/app.*; chmod 640 "$CONF_DIR/tls/app.key"; chmod 644 "$CONF_DIR/tls/app.crt"
fi

say "Relais vidéo (coturn)"
# coturn aide les participants qui ne peuvent pas se joindre directement (box, téléphone, pare-feu)
TURN=$CONF_DIR/turnserver.conf
if [[ ! -s $CONF_DIR/turn.secret ]]; then (umask 077; openssl rand -hex 32 > "$CONF_DIR/turn.secret"); fi
chown root:"$APP_USER" "$CONF_DIR/turn.secret"; chmod 640 "$CONF_DIR/turn.secret"
IPL=$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -m1 -E '^[0-9.]+$' || true)
[[ -n $IPPUB ]] && { [[ $IPPUB =~ ^[0-9.]+$ ]] || die "--ip-publique : une adresse IPv4 est attendue."; echo "$IPPUB" > "$CONF_DIR/ip-publique"; }
[[ -z $IPPUB && -s $CONF_DIR/ip-publique ]] && IPPUB=$(cat "$CONF_DIR/ip-publique")
cat > "$TURN" <<EOF
# écrit par install.sh : relancez-le pour changer l'adresse publique (--ip-publique)
listening-port=3478
min-port=49160
max-port=49400
fingerprint
use-auth-secret
static-auth-secret=$(cat "$CONF_DIR/turn.secret")
realm=$SERVICE
${IPL:+relay-ip=$IPL}
${IPPUB:+external-ip=$IPPUB/$IPL}
user-quota=40
total-quota=600
stale-nonce=600
no-cli
no-tls
no-dtls
no-multicast-peers
no-software-attribute
syslog
# le relais ne doit pas servir à atteindre le réseau interne : seule l'adresse de ce serveur est admise
denied-peer-ip=0.0.0.0-0.255.255.255
denied-peer-ip=10.0.0.0-10.255.255.255
denied-peer-ip=100.64.0.0-100.127.255.255
denied-peer-ip=127.0.0.0-127.255.255.255
denied-peer-ip=169.254.0.0-169.254.255.255
denied-peer-ip=172.16.0.0-172.31.255.255
denied-peer-ip=192.168.0.0-192.168.255.255
denied-peer-ip=::1
denied-peer-ip=fc00::-fdff:ffff:ffff:ffff:ffff:ffff:ffff:ffff
denied-peer-ip=fe80::-febf:ffff:ffff:ffff:ffff:ffff:ffff:ffff
${IPL:+allowed-peer-ip=$IPL}
EOF
id turnserver >/dev/null 2>&1 && chown root:turnserver "$TURN"; chmod 640 "$TURN"
cat > /etc/systemd/system/$SERVICE-relais.service <<EOF
[Unit]
Description=$PRODUCT : relais vidéo (coturn)
After=network-online.target
Wants=network-online.target

[Service]
User=turnserver
Group=turnserver
ExecStart=/usr/bin/turnserver -c $TURN --pidfile=
Restart=always
RestartSec=5
LimitNOFILE=65536
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
EOF
# le service coturn de Debian utiliserait le même port : arrêté sauf s'il a déjà été réglé par vous
# (« réglé » = différent du fichier livré par le paquet)
if [[ -f /etc/turnserver.conf ]] && ! dpkg-query -W -f='${Conffiles}\n' coturn 2>/dev/null | grep -q "/etc/turnserver.conf $(md5sum < /etc/turnserver.conf | cut -d' ' -f1)"; then
  warn "Un coturn déjà réglé existe dans /etc/turnserver.conf : le relais de $PRODUCT n'est pas démarré, pour ne pas le gêner."
else
  systemctl disable --now coturn >/dev/null 2>&1 || true
  systemctl daemon-reload; systemctl enable $SERVICE-relais >/dev/null 2>&1 || true
  if systemctl restart $SERVICE-relais; then ok "relais démarré ${IPPUB:+(adresse publique $IPPUB)}"; else warn "Le relais n'a pas démarré : journalctl -u $SERVICE-relais"; fi
fi

say "Configuration"
if [[ $UPDATE -eq 0 ]]; then
  cat > "$CONF_DIR/app.json" <<EOF
{
  "ecoute": "$([[ $HTTP -eq 1 ]] && echo 127.0.0.1 || echo 0.0.0.0)",
  "port": $PORT,
  "https": $([[ $HTTP -eq 1 ]] && echo false || echo true),
  "cert": "$CONF_DIR/tls/app.crt",
  "cle": "$CONF_DIR/tls/app.key"
}
EOF
else
  sed -i -E "s/(\"port\": *)[0-9]+/\1$PORT/" "$CONF_DIR/app.json"
fi
chown root:"$APP_USER" "$CONF_DIR/app.json"; chmod 640 "$CONF_DIR/app.json"
itsm base ${ORG:+--organisation "$ORG"}
[[ $HTTP -eq 1 || -z $IP ]] || itsm base --url "https://$IP:$PORT" >/dev/null

if itsm motdepasse admin --existe; then
  ok "comptes existants conservés"
else
  if [[ $PW_STDIN -eq 1 ]]; then IFS= read -r PW; else
    while true; do
      read -rsp "  Mot de passe de l'administrateur « admin » (12 caractères min.) : " PW; echo
      read -rsp "  Confirmez : " PW2; echo
      [[ "$PW" == "$PW2" && ${#PW} -ge 12 ]] && break
      warn "Les mots de passe ne correspondent pas ou sont trop courts."
    done
  fi
  printf '%s\n' "$PW" | itsm motdepasse admin --stdin || die "Mot de passe refusé. Relancez l'installation avec un autre mot de passe."
  unset PW PW2
fi
if [[ $DEMO -eq 1 ]]; then itsm demo || warn "Données d'exemple non ajoutées."; fi

# ---------------------------------------------------------------------------
say "Commandes d'administration"
commande() {   # nom, action, description
  cat > "/usr/local/sbin/mcie-visio-$1" <<EOF
#!/bin/sh
# $PRODUCT : $3
[ "\$(id -u)" = 0 ] || { echo "Lancez : sudo mcie-visio-$1"; exit 1; }
cd $APP_DIR && exec runuser -u $APP_USER -- env MCIE_CONF=$CONF_DIR/app.json MCIE_DATA=$DATA_DIR python3 -m mcsocle $2 "\$@"
EOF
  chmod 755 "/usr/local/sbin/mcie-visio-$1"
}
commande diagnostic diagnostic "diagnostic complet"
commande sauvegarde sauvegarder "sauvegarde immédiate"
commande motdepasse motdepasse "change un mot de passe (admin par défaut)"
cat > /usr/local/sbin/mcie-visio-restaurer <<EOF
#!/bin/sh
# $PRODUCT : restaure une sauvegarde (base et documents)
[ "\$(id -u)" = 0 ] || { echo "Lancez : sudo mcie-visio-restaurer ARCHIVE"; exit 1; }
[ -f "\${1:-}" ] || { echo "Usage : sudo mcie-visio-restaurer /chemin/mcie-visio-AAAAMMJJ-HHMMSS.tar.gz"; ls -1t $DATA_DIR/sauvegardes/*.tar.gz 2>/dev/null; exit 1; }
printf 'Les données actuelles vont être remplacées par celles de %s. Continuer ? [o/N] ' "\$1"; read -r r
case "\$r" in o|O|y|Y) ;; *) exit 1 ;; esac
T=\$(mktemp -d $DATA_DIR/.restauration-XXXXXX); cp "\$1" "\$T/a.tar.gz"; chown -R $APP_USER:$APP_USER "\$T"
systemctl stop $SERVICE
cd $APP_DIR; runuser -u $APP_USER -- env MCIE_CONF=$CONF_DIR/app.json MCIE_DATA=$DATA_DIR python3 -m mcsocle restaurer "\$T/a.tar.gz"; CODE=\$?
rm -rf "\$T"; systemctl start $SERVICE; exit \$CODE
EOF
cat > /usr/local/sbin/mcie-visio-certificat <<EOF
#!/bin/sh
# $PRODUCT : installe un certificat (Let's Encrypt, autorité interne…) ; à relancer après chaque renouvellement
[ "\$(id -u)" = 0 ] || { echo "Lancez : sudo mcie-visio-certificat CERTIFICAT CLE"; exit 1; }
[ -f "\${1:-}" ] && [ -f "\${2:-}" ] || { echo "Usage : sudo mcie-visio-certificat /etc/letsencrypt/live/NOM/fullchain.pem /etc/letsencrypt/live/NOM/privkey.pem"; exit 1; }
A=\$(openssl x509 -in "\$1" -noout -pubkey 2>/dev/null); B=\$(openssl pkey -in "\$2" -pubout 2>/dev/null)
[ -n "\$A" ] && [ "\$A" = "\$B" ] || { echo "Ce certificat et cette clé ne vont pas ensemble."; exit 1; }
install -m 644 -o root -g $APP_USER "\$1" $CONF_DIR/tls/app.crt && install -m 640 -o root -g $APP_USER "\$2" $CONF_DIR/tls/app.key
systemctl restart $SERVICE && echo "Certificat installé."
EOF
chmod 755 /usr/local/sbin/mcie-visio-restaurer /usr/local/sbin/mcie-visio-certificat
ok "mcie-visio-diagnostic, -sauvegarde, -restaurer, -motdepasse, -certificat"


say "Service systemd"
cat > /etc/systemd/system/$SERVICE.service <<EOF
[Unit]
Description=$PRODUCT (visioconférence et réunions en ligne)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$APP_USER
Group=$APP_USER
WorkingDirectory=$APP_DIR
Environment=MCIE_CONF=$CONF_DIR/app.json
Environment=MCIE_DATA=$DATA_DIR
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart=/usr/bin/python3 -m mcsocle serveur
Restart=always
RestartSec=3
UMask=0027
# le service ne peut écrire que dans son dossier de données
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
ReadWritePaths=$DATA_DIR
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK
RestrictSUIDSGID=yes
LockPersonality=yes
CapabilityBoundingSet=

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable -q $SERVICE
systemctl restart $SERVICE
PRET=0
for _ in $(seq 1 20); do
  if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then PRET=1; break; fi
  sleep 1
done
[[ $PRET -eq 1 ]] && ok "portail démarré sur le port $PORT" || warn "Le portail ne répond pas encore : sudo journalctl -u $SERVICE -n 50"

if [[ $HTTP -eq 0 ]]; then
  if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
    ufw allow "$PORT/tcp" >/dev/null; ok "port $PORT/TCP ouvert dans ufw"
  elif command -v firewall-cmd >/dev/null 2>&1 && firewall-cmd --state >/dev/null 2>&1; then
    firewall-cmd -q --permanent --add-port="$PORT/tcp"; firewall-cmd -q --reload; ok "port $PORT/TCP ouvert dans firewalld"
  elif command -v nft >/dev/null 2>&1 && nft list ruleset 2>/dev/null | grep -qE "hook input.*policy drop"; then
    warn "Pare-feu nftables actif : ouvrez le port $PORT/TCP."
  fi
fi

echo
echo "${c_ok}${c_b}$([[ $UPDATE -eq 1 ]] && echo "Mise à jour terminée." || echo "Installation terminée.")${c_0}"
cat <<EOF

  Portail        : http$([[ $HTTP -eq 1 ]] || echo s)://${IP:-<adresse-ip>}:$PORT   (utilisateur « admin »)
  Relais vidéo   : 3478 (UDP et TCP), 49160 à 49400 (UDP)
  Données        : $DATA_DIR (base, documents, sauvegardes)
  Certificat     : $CONF_DIR/tls/app.crt (le navigateur affiche un avertissement la première fois)
  Diagnostic     : sudo mcie-visio-diagnostic
EOF
