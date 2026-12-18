# Où publier l'ISO MCIE Server

L'ISO (`mcie-server-1.0.0-debian-13-amd64-netinst.iso`, environ 800 Mo) **ne va pas dans le dépôt** : GitHub refuse les fichiers de plus de 100 Mo
(et vous voulez des fichiers de moins de 25 Mo pour pouvoir tout téléverser par le site) ; le fichier `.gitignore` l'exclut. Publiez-la dans une **Release** :

1. Créez l'ISO : `sh iso/construire-iso.sh debian-13.X.0-amd64-netinst.iso` → ISO + `.sha256` (voir le [Guide 9](../docs/pdf/mcie-server-09-construction-iso.pdf)).
2. GitHub › **Releases › Draft a new release** › étiquette `v1.0.0` › titre « MCIE Server 1.0.0 ».
3. Déposez l'ISO, son `.sha256`, `telechargements/mcie-server-1.0.0-debian13.zip` et `telechargements/SHA256SUMS`
   (« Attach binaries », jusqu'à 2 Go par fichier), puis **Publish release**.
4. Lien permanent : `https://github.com/mcie-project/mcie-server/releases/download/v1.0.0/mcie-server-1.0.0-debian-13-amd64-netinst.iso`

**Automatique (conseillé)** : le workflow `.github/workflows/iso.yml` télécharge l'ISO officielle Debian 13 (somme vérifiée), construit l'ISO MCIE Server
sur les serveurs de GitHub, puis crée la **Release** « MCIE Server X.Y.Z pour Debian 13 » avec ses notes et tous les fichiers : ISO, zip de l'application,
kit ISO, documentation, `SHA256SUMS`. Deux façons de le lancer :

- `publier/publier-github.bat` (ou `.sh`) : il pousse l'étiquette `vX.Y.Z`, ce qui déclenche le workflow ;
- sur GitHub : onglet **Actions › ISO › Run workflow** (case « Publier aussi la Release » cochée).

Comptez 10 à 15 minutes ; suivez l'avancement dans l'onglet **Actions**. Si la Release n'apparaît pas : **Settings › Actions › General ›
Workflow permissions › Read and write permissions**, puis relancez.

Vérifier une ISO téléchargée : `sha256sum -c mcie-server-1.0.0-debian-13-amd64-netinst.iso.sha256`.

Les serveurs installés trouvent la nouvelle version avec `sudo mcie-mise-a-jour --verifier` ou **Aide › Mise à jour (GitHub)** :
gardez le nom de zip `mcie-server-X.Y.Z-debian13.zip`.
