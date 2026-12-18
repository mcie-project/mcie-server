---
numero: 7
titre: Sécurité
sous: fail2ban, détection d'intrusion Suricata, bouclier anti-menaces, antivirus, SSH, certificats et bonnes pratiques
image: captures/bouclier.png
---
# Sécurité

## 1. Les couches de protection

| Couche | Module | Protège contre |
|---|---|---|
| Pare-feu par zones | Pare-feu et passerelle | tout trafic non prévu |
| Listes d'adresses malveillantes | Bouclier anti-menaces | réseaux connus pour attaquer ou héberger des logiciels malveillants |
| Bannissement | fail2ban | essais de mots de passe (SSH, portail, web, FTP) |
| Analyse du trafic | Détection d'intrusion (Suricata) | attaques connues (exploits, analyses de ports, trafic de logiciels malveillants) |
| Fichiers | Antivirus (ClamAV) | fichiers infectés déposés dans les partages et les sites |
| Accès | Réseaux de confiance, 2FA, SSH limité | prise de contrôle du serveur |
| Système | Mises à jour automatiques | failles corrigées par Debian |

## 2. fail2ban

![fail2ban](images/captures/fail2ban.png)

Prisons : **sshd**, **mcie-admin** (portail), **recidive** (une semaine pour les récidivistes), **apache-auth** (si le web est actif), **vsftpd** (si le FTP est actif). Réglages : nombre d'échecs (5), fenêtre (10 min), durée (60 min), adresses jamais bannies (en plus des réseaux de confiance). La page liste les adresses bannies avec un bouton **Débannir**.

```bash
sudo fail2ban-client status ; sudo fail2ban-client status sshd
```

## 3. Bouclier anti-menaces

![Bouclier anti-menaces](images/captures/bouclier.png)

Chaque jour (4 h 20), `mcie-bouclier` télécharge les listes (par défaut **FireHOL level 1** et **Spamhaus DROP**), garde les seules adresses publiques et les charge dans le pare-feu (`set bouclier4`) : tout trafic depuis ou vers ces adresses est bloqué, y compris celui des postes du réseau local. Les **exceptions** et les réseaux de confiance ne sont jamais bloqués.

## 4. Détection d'intrusion (Suricata)

| Mode | Fonctionnement |
|---|---|
| **IDS** (détection) | écoute l'interface rouge (af-packet), signale sans bloquer : sans risque |
| **IPS** (blocage) | le trafic traversant passe par Suricata (nfqueue) ; en cas d'arrêt de Suricata, le trafic continue (`bypass`) |

Règles **ET Open** mises à jour chaque nuit (`suricata-update`) ; jeux supplémentaires possibles. Les dernières alertes s'affichent dans la page (date, gravité, adresses, signature).

![Détection d'intrusion](images/captures/ips.png)

## 5. Antivirus

ClamAV : signatures mises à jour plusieurs fois par jour (freshclam), **analyse hebdomadaire** des dossiers choisis (partages, dossiers personnels, sites), **quarantaine** (`/var/lib/mcie-server/quarantaine`), alerte par e-mail si un fichier infecté est trouvé. Bouton *Analyser maintenant*.

## 6. SSH

*Système › SSH* : port, connexion root (autorisée, par clé seulement, interdite), connexion par mot de passe. Conseils :

- clés SSH (`ssh-copy-id`) puis *par clé seulement* ;
- jamais de port 22 ouvert sur la box : passez par le **VPN** ;
- la limitation (10 connexions par minute) et fail2ban protègent même sur le réseau local.

## 7. Bonnes pratiques

1. Mot de passe admin personnel + **double authentification**.
2. **Réseaux de confiance** limités au réseau local (`192.168.0.0/24` plutôt que `192.168.0.0/16`).
3. **Let's Encrypt** pour le portail et les sites (pas d'habitude d'accepter les alertes de certificat).
4. **Mises à jour automatiques** actives ; redémarrage automatique la nuit si possible.
5. **Sauvegarde** hors du serveur, testée (restauration d'un fichier chaque mois).
6. Diagnostic hebdomadaire ; e-mail des alertes renseigné (surveillance toutes les 10 minutes).
