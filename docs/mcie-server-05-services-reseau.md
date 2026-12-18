> **MCIE Server 1.0.0** · Guide 5 · 18 décembre 2026 · [PDF](pdf/mcie-server-05-services-reseau.pdf) · [HTML](html/mcie-server-05-services-reseau.html)

# DNS, DHCP, heure, VPN et proxy

## 1. DNS et DHCP (dnsmasq)

![DNS et DHCP](images/captures/dhcpdns.png)

### 1.1 DNS local

- **Serveur DNS du réseau local** : cache, noms des machines (`nas.lan.inframcie.fr`), noms DHCP automatiquement connus.
- **DNS amont** : ceux des *Réglages du serveur* (ex. `192.168.0.2, 1.1.1.1`).
- **Transferts conditionnels** : `inframcie.fr` → `192.168.0.2` : les noms du domaine sont demandés au NAS Synology qui héberge la zone.
- **Noms DNS locaux** : `nas` → `192.168.0.2`.
- **Bloquer la publicité** : liste mise à jour chaque nuit (`mcie-pub`).
- **DNSSEC** : validation facultative.

### 1.2 DHCP

| Liste | Exemple |
|---|---|
| Plage | interface `enp1s0`, `192.168.0.100` → `192.168.0.199`, bail 24 h, passerelle (vide : ce serveur s'il est passerelle) |
| Réservation | `imprimante-accueil`, `00:11:22:33:44:55`, `192.168.0.50` |

Les baux en cours s'affichent en haut de la page. **Un seul serveur DHCP par réseau** : coupez celui de la box ou du routeur TP-Link avant d'activer celui de MCIE.

**PXE** : cochez *Démarrage réseau*, déposez `pxelinux.0` (ou `ipxe.efi`) dans `/srv/tftp`.

## 2. Heure réseau (chrony)

Horloge synchronisée sur `fr.pool.ntp.org` ; **serveur de temps** pour les zones verte et bleue (option NTP annoncée par le DHCP). Indispensable à Active Directory.

```bash
chronyc tracking ; chronyc sources
```

## 3. VPN

![VPN : WireGuard avec QR code](images/captures/vpn.png)

### 3.1 WireGuard (conseillé)

1. *Réglages* : WireGuard actif, port UDP `51820`, réseau du tunnel `10.99.0.0/24`, **adresse publique** (ex. `vpn.inframcie.fr`), réseaux accessibles (vide = réseaux verts), *tout le trafic* (oui pour un Wi-Fi public).
2. *Postes et sites* › Ajouter `portable-serge`, type *poste nomade* : MCIE crée les clés et attribue l'adresse `10.99.0.2`.
3. **Appliquer**.
4. Sur le poste : lien **.conf** (Windows, macOS, Linux : *Importer un tunnel*) ou **QR code** (Android, iPhone : appli WireGuard › « + » › Scanner).
5. Sur la box : redirection **UDP 51820** vers le serveur.

**Site distant** : type *site*, réseaux du site (`192.168.20.0/24`), adresse du site si elle est fixe ; importez le .conf sur le routeur ou le serveur du site.

Clé publique fournie par le pair ? Collez-la dans *Clé publique du pair* : MCIE ne crée alors pas de clé privée pour lui.

### 3.2 OpenVPN

Pour les postes qui ne peuvent pas utiliser WireGuard : *OpenVPN actif*, port `1194`, UDP. À la première application, MCIE crée l'**autorité de certification** (easy-rsa) ; chaque poste ajouté reçoit son certificat et un fichier **.ovpn tout-en-un** à importer dans OpenVPN Connect. Supprimer un poste **révoque** son certificat.

## 4. Proxy web et filtrage (Squid)

![Proxy web et filtrage](images/captures/proxy.png)

| Réglage | Effet |
|---|---|
| Port | `3128` (à régler dans les navigateurs ou par GPO) |
| Mode transparent | le trafic HTTP (port 80) des zones verte et bleue passe par le proxy sans réglage (serveur passerelle) |
| Cache | 2 Go par défaut |
| Domaines bloqués / autorisés | un par ligne ; les sous-domaines suivent |
| Horaires | `08:00-19:00` : Internet seulement dans ce créneau |
| Recherche sécurisée | Google, Bing et YouTube en mode strict (par le DNS local) |

> Le HTTPS n'est pas déchiffré (respect de la vie privée, pas de certificat à installer) : le filtrage HTTPS se fait sur le **nom de domaine** (méthode CONNECT ou DNS).

```bash
sudo tail -f /var/log/squid/access.log
```
