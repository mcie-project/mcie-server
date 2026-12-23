# Kit ISO MCIE Server 2.0.0

Fabrique l'ISO **MCIE Server** (Debian 13 net install + MCIE Server) à partir de l'ISO officielle Debian.

```bash
sudo apt-get install -y xorriso cpio gzip
sh construire-iso.sh debian-13.X.0-amd64-netinst.iso            # serveur proposé par défaut
sh construire-iso.sh --bureau debian-13.X.0-amd64-netinst.iso   # bureau Xfce proposé par défaut
```

| Fichier | Rôle |
|---|---|
| `construire-iso.sh` | extraction, preseed dans les initrd, bandeau, copie de l'application, menu, reconstruction BIOS + UEFI (3 méthodes) |
| `menu-demarrage.sh` | menu de démarrage MCIE : isolinux (fond, couleurs, entrées) et GRUB (thème complet, entrées) |
| `preseed.cfg` | réponses Debian (français, miroir, fuseau) ; disques et comptes demandés |
| `reponses.cfg.exemple` | installation sans questions (copier en `reponses.cfg`) |
| `mcie/questions.sh`, `mcie/mcie.templates` | questions MCIE dans l'installateur : type, profil, **applications à installer** (GLPI, OCS Inventory, Zabbix, Kanboard, Nextcloud — cases à cocher, dernières versions téléchargées au premier démarrage), domaine, nom, e-mail |
| `mcie/late.sh` | fin d'installation : copie de l'application |
| `mcie/premier-demarrage.sh` + `.service` | installation au premier démarrage |
| `mcie/bureau.sh` | variante bureau : autorité locale, Firefox sur le portail |
| `mcie/theme/` | fonds 640x480 et 1024x768, barre de sélection GRUB, bandeau de l'installateur (`docs/outils/theme.py`) |

Méthode complète : guide 9 (`docs/pdf/mcie-server-09-construction-iso.pdf`). Publication : [ISO-RELEASES.md](ISO-RELEASES.md).
