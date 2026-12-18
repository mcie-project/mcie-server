# Où publier l'ISO MCIE Server

L'ISO (`mcie-server-1.0.0-debian-13-amd64-netinst.iso`, environ 800 Mo) **ne va pas dans le dépôt** : GitHub refuse les fichiers de plus de 100 Mo
(et vous voulez des fichiers de moins de 25 Mo pour pouvoir tout téléverser par le site) ; le fichier `.gitignore` l'exclut. Publiez-la dans une **Release** :

1. Créez l'ISO : `sh iso/construire-iso.sh debian-13.X.0-amd64-netinst.iso` → ISO + `.sha256` (voir le [Guide 9](../docs/pdf/mcie-server-09-construction-iso.pdf)).
2. GitHub › **Releases › Draft a new release** › étiquette `v1.0.0` › titre « MCIE Server 1.0.0 ».
3. Déposez l'ISO, son `.sha256`, `telechargements/mcie-server-1.0.0-debian13.zip` et `telechargements/SHA256SUMS`
   (« Attach binaries », jusqu'à 2 Go par fichier), puis **Publish release**.
4. Lien permanent : `https://github.com/mcie-project/mcie-server/releases/download/v1.0.0/mcie-server-1.0.0-debian-13-amd64-netinst.iso`

**Automatique** : le workflow `.github/workflows/iso.yml` construit l'ISO et le zip, et les joint à la Release quand vous poussez une étiquette
`v*` (`git tag v1.0.0 && git push origin v1.0.0`) — rien à téléverser à la main.

Vérifier une ISO téléchargée : `sha256sum -c mcie-server-1.0.0-debian-13-amd64-netinst.iso.sha256`.

Les serveurs installés trouvent la nouvelle version avec `sudo mcie-mise-a-jour --verifier` ou **Aide › Mise à jour (GitHub)** :
gardez le nom de zip `mcie-server-X.Y.Z-debian13.zip`.
