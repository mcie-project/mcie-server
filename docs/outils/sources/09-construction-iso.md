---
numero: 9
titre: Construction de l'ISO
sous: Le kit ISO MCIE Server, le menu de démarrage (thème GRUB et isolinux), l'installation sans questions, GitHub Actions et la publication
image: demarrage/menu-bios.png
---
# Construction de l'ISO

## 1. Principe

L'ISO MCIE Server est l'ISO officielle **Debian 13 net install**, à laquelle le kit ajoute :

![Contenu de l'ISO MCIE Server](images/04-iso.svg)

| Ajout | Rôle |
|---|---|
| `preseed.cfg` (dans les initrd) | langue, clavier, miroir, fuseau en français ; partitionnement et comptes restent demandés |
| `/mcie/questions.sh` + `mcie.templates` | questions MCIE : type, profil, domaine, nom, e-mail Let's Encrypt |
| `/mcie/late.sh` | copie MCIE Server dans le système installé, programme le premier démarrage |
| `/mcie/premier-demarrage.sh` + service | lance `install.sh` avec les réponses, SSH, énergie, bureau |
| `/mcie/bureau.sh` | variante bureau : autorité locale MCIE (Firefox sans alerte), Firefox sur le portail |
| `/mcie/mcie-server-X.Y.Z/` | l'application, ses scripts, ses guides PDF |
| bandeau de l'installateur graphique | MCIE Server à la place du logo Debian |
| menu de démarrage | fonds, couleurs, thème GRUB, entrées *serveur* et *bureau* |

## 2. Fabriquer l'ISO

Sur Debian, Ubuntu ou WSL :

```bash
sudo apt-get install -y xorriso cpio gzip
wget https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/debian-13.X.0-amd64-netinst.iso
git clone https://github.com/mcie-project/mcie-server.git
sh mcie-server/iso/construire-iso.sh debian-13.X.0-amd64-netinst.iso
# → mcie-server-{{VERSION}}-debian-13-amd64-netinst.iso et son .sha256
```

Options : `--bureau` (« bureau graphique » proposé par défaut), second argument = nom de l'ISO produite.

Le démarrage **BIOS et UEFI** de l'ISO d'origine est conservé ; trois méthodes de reconstruction sont essayées dans l'ordre (options relues dans l'ISO d'origine, recette classique isohybrid, `-boot_image any replay`). L'ISO produite contient toujours deux images d'amorçage, vérifiées à la fin.

## 3. Le menu de démarrage

Le script `iso/menu-demarrage.sh` habille les deux chargeurs :

| | BIOS (isolinux) | UEFI (GRUB) |
|---|---|---|
| Fond | `fond-640x480.png` | `fond-1024x768.png` (`/boot/grub/mcie-fond.png`) |
| Présentation | couleurs MCIE (`stdmenu.cfg`), textes en ASCII | thème complet `/boot/grub/theme/mcie/theme.txt` : liste dans le panneau, barre de sélection cyan (`select_*.png`), compte à rebours |
| Entrées ajoutées | `mcie.cfg` : serveur, bureau Xfce | copies de « Graphical install » avec `mcie_type=serveur` / `bureau` |
| Titres | « Installer MCIE Server (assistant graphique / texte) », « Options avancées (Debian) » | idem, accents compris |

Les images viennent de `docs/outils/theme.py` (même graphisme que le portail et le fond d'écran) :

```bash
python3 docs/outils/theme.py      # fonds ISO, sélection GRUB, bandeau, fonds d'écran 1920x1080 / 1600x1200 / 2560x1440, icônes
```

## 4. Installation sans questions

Copiez `iso/reponses.cfg.exemple` en `iso/reponses.cfg` avant de construire :

```ini
TYPE=serveur
DOMAINE=inframcie.fr
HOTE=serveur.inframcie.fr
PROFIL=fichiers
APPLIS=glpi,nextcloud
EMAIL_LE=
MDP_ADMIN=
```

`APPLIS` (facultatif) : `glpi`, `ocs`, `zabbix`, `kanboard`, `nextcloud`, séparés par des virgules. Les images des applications ne sont **pas** mises dans l'ISO : elles sont téléchargées au premier démarrage, toujours dans leur dernière version. Au menu de démarrage, `mcie_profil=…` et `mcie_applis=…` sur la ligne du noyau évitent aussi les questions correspondantes.

> `reponses.cfg` est copié **en clair** sur l'ISO : ne diffusez pas une ISO qui contient `MDP_ADMIN`. Sans lui, le compte est `admin` / `admin`, à changer à la première connexion.

## 5. Tester

```bash
qemu-system-x86_64 -m 4096 -enable-kvm -cdrom mcie-server-{{VERSION}}-debian-13-amd64-netinst.iso -hda disque.qcow2         # BIOS
qemu-system-x86_64 -m 4096 -enable-kvm -bios /usr/share/ovmf/OVMF.fd -cdrom mcie-server-….iso -hda disque.qcow2            # UEFI
```

VirtualBox : nouvelle machine Debian 64 bits, 4 Go, 25 Go, *Activer EFI* pour tester l'UEFI.

## 6. GitHub Actions et publication

Le workflow `.github/workflows/iso.yml` : contrôle Python et `sh -n`, téléchargement et vérification de l'ISO Debian officielle, construction, zip de l'application et `SHA256SUMS`, artefact de 30 jours ; sur une étiquette `v*`, tout est joint à la **Release**.

```bash
git tag v{{VERSION}} && git push origin v{{VERSION}}
```

L'ISO (environ 800 Mo) ne va jamais dans le dépôt (limite GitHub de 100 Mo par fichier) : uniquement dans les **Releases**.
