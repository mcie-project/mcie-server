---
numero: 3
titre: Réseau, pare-feu et passerelle
sous: Zones vert / rouge / bleu / orange, VLAN, ponts, agrégats, PPPoE, NAT, redirections de ports, règles, limitation de débit
image: 03-zones.svg
---
# Réseau, pare-feu et passerelle

## 1. Les zones

MCIE Server reprend les **rôles** de NethServer 7. Chaque interface appartient à une zone :

![Les quatre zones](images/03-zones.svg)

| Zone | Usage | Par défaut |
|---|---|---|
| **Vert** | réseau local de confiance (postes, NAS, imprimantes) | voit tout ; voit le portail et SSH |
| **Rouge** | Internet (box en mode routeur ou modem PPPoE) | ne voit que les services ouverts à « tout le monde » |
| **Bleu** | invités, Wi-Fi public | Internet seulement (réglable) |
| **Orange** | DMZ : serveurs exposés | Internet ; pas le vert (réglable) |

Les tunnels VPN (`wg0`, `tun-mcie`) font partie de la zone verte.

## 2. La page Réseau

![Page Réseau](images/captures/reseau.png)

1. **Interfaces détectées** : nom, état, adresses, MAC. Le bouton *Reprendre ces interfaces dans MCIE* les déclare en zone verte avec leurs adresses actuelles.
2. **Zones** : modifiez chaque interface (zone, adresse fixe ou DHCP, passerelle).
3. **Types** : carte réseau, **VLAN** (`enp1s0.30`, parent `enp1s0`), **pont** (`br0`, membres `enp1s0 enp2s0`), **agrégat** (`bond0`, mode actif / secours), **alias** (adresse supplémentaire), **PPPoE** (identifiant et mot de passe du FAI, sur la carte reliée au modem).
4. **Routes statiques** : réseau + passerelle (ex. un site distant derrière un routeur).
5. **Configuration IP** : cochez *MCIE Server écrit /etc/network/interfaces* pour que MCIE gère aussi les adresses. Sinon seules les zones servent (pare-feu, DHCP, Samba) et l'adressage reste celui de Debian ou de NetworkManager.

> Chaque changement de réseau se **confirme** : sans clic sur *Garder ces réglages* sous 3 minutes, l'ancienne configuration revient seule.

## 3. Le pare-feu

![Pare-feu et passerelle](images/captures/parefeu.png)

Le pare-feu est écrit en **nftables** dans `/etc/nftables.conf` (table `inet mcie`). Principe : tout est refusé, sauf :

- les connexions déjà établies ;
- le portail (10990) et SSH depuis la zone verte et les **réseaux de confiance** — jamais coupés ;
- les ports des **modules actifs**, ouverts automatiquement dans les zones prévues (Samba et DNS : vert et bleu ; VPN et web : tout le monde…) ;
- vos **services ouverts** ajoutés à la main.

| Réglage | Effet |
|---|---|
| Ce serveur est la passerelle Internet | routage IPv4 / IPv6 + **NAT** (masquerade) sur les interfaces rouges |
| Répondre au ping depuis Internet | sinon le ping venant du rouge est ignoré |
| Journaliser les paquets refusés | lignes `MCIE-REFUS-ENTREE` / `MCIE-REFUS-ROUTAGE` dans Journaux |
| Zone bleue : Internet seulement | les invités ne voient pas le réseau vert |
| Zone orange : accès au vert | ouvre la DMZ vers le réseau local (déconseillé) |
| Limiter les connexions SSH | 10 nouvelles connexions par minute et par adresse |

### 3.1 Redirections de ports

Pour publier un service du réseau local : *Redirections* › Ajouter.

| Champ | Exemple |
|---|---|
| Port externe | `8443` (ou une plage `27015-27030`) |
| Protocole | TCP, UDP, ou les deux |
| Adresse interne | `192.168.0.2` (NAS Synology) |
| Port interne | `5001` (vide : même port) |
| Sources autorisées | vide = tout Internet ; ou `203.0.113.0/24` |

### 3.2 Règles entre zones

Une règle filtre le trafic **traversant** le serveur : source et destination sont une zone (`vert`, `bleu`, `orange`, `rouge`), une adresse ou un réseau. Exemple : interdire l'envoi de courrier direct depuis le Wi-Fi invités : source `bleu`, destination `rouge`, TCP 25, *rejeter*.

### 3.3 Limitation de débit

*Limitation de débit* › réseau `192.168.30.0/24`, 20 Mbit/s : le trafic descendant vers ce réseau est plafonné (pratique pour le Wi-Fi invités).

## 4. Cas courant : box Free + routeur

Chez vous, la Freebox fournit Internet et un routeur TP-Link distribue les adresses. Deux installations possibles :

| Montage | Zones MCIE | Ce qu'il faut sur la box |
|---|---|---|
| **Serveur sur le réseau local** (le plus simple) | une carte, zone **verte** ; pas de passerelle | redirections des seuls services publiés (VPN 51820/UDP, web 80/443) vers le serveur |
| **MCIE Server passerelle** | carte 1 verte (LAN, DHCP par MCIE), carte 2 rouge (vers la box) | box en mode routeur, « DMZ » ou redirections vers l'adresse rouge du serveur ; désactiver le DHCP du TP-Link (ou le mettre en point d'accès) |

> Ne redirigez jamais le port 10990, SSH (22) ni Samba (445) depuis la box : utilisez le VPN.

## 5. Vérifier

```bash
sudo nft list ruleset                       # règles chargées
sudo journalctl -k -g MCIE-REFUS -n 50      # derniers refus
ip -br address ; ip route                   # adresses et routes
```
