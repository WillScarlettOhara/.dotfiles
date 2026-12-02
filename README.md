# Restaurer et sauvegarder une sélection de dotfiles

Depuis le clone sur CachyOS, ouvrir le menu voulu. Saisir les noms ou numéros séparés par des espaces. Entrée vide quitte le menu. Les deux scripts utilisent le même catalogue.

```bash
cd ~/.dotfiles
bash bootstrap.sh   # restaurer
bash save.sh        # sauvegarder
```

Sur une installation neuve, il faut Git et Python 3. Cloner le dépôt puis lancer le menu. Un bootstrap téléchargé séparément sait aussi retrouver le clone dans `~/.dotfiles` ou le créer par HTTPS.

```bash
git clone https://github.com/WillScarlettOhara/.dotfiles.git ~/.dotfiles
cd ~/.dotfiles
bash bootstrap.sh --list
bash bootstrap.sh --dry-run alacritty tmux zsh
bash bootstrap.sh --install --terminal-kde alacritty tmux zsh
```

Alacritty ouvre la session tmux `main` avec Zsh. Sélectionner les trois composants pour retrouver aussi les raccourcis et les préférences du shell. Ghostty reste un choix distinct. Pour choisir aussi Alacritty comme terminal par défaut de Plasma, ajouter `--terminal-kde` à sa restauration. Pour les plugins tmux, la configuration attend TPM dans `~/.tmux/plugins/tpm`. Zinit télécharge les plugins Zsh au premier lancement.

## Fichiers et conflits

- **Dépôt** — `save.sh` copie les fichiers sélectionnés de la session vers le clone local. Les dossiers Neovim et uosc reprennent la liste des fichiers suivis par Git. Ajouter explicitement au dépôt tout nouveau fichier à gérer dans ces dossiers. Relire `git diff` et les nouveaux fichiers avant de publier, notamment si les réglages de Git ou Zsh ont été personnalisés.
- **Restic** — chaque composant sauvegardé crée un snapshot étiqueté. La restauration cherche le dernier snapshot contenant ses chemins, y compris les anciens snapshots groupés de ce dépôt pour le même chemin utilisateur. `--snapshot ID` permet d’en choisir un autre. Le stockage par défaut est `rclone:OneDrive:Backup_PC/restic-repo`. Les variables Restic usuelles permettent d’utiliser un autre dépôt ou une autre méthode d’authentification.
- **Bitwarden** — `ssh` traite la paire Ed25519 de l’entrée de type clé SSH **SSH GitHub** et `rclone` la note **Config Rclone**. Installer la CLI officielle `bw` avant ces opérations. En cas d’homonymes, le script affiche leurs identifiants et accepte `DOTFILES_BW_SSH_ID`, `DOTFILES_BW_RCLONE_ID` et `DOTFILES_BW_RESTIC_PASSWORD_ID`. Pour Restic, saisir le mot de passe à son invite ou ajouter `--bw-password` pour le lire dans **Restic Password**. L’accès à OneDrive utilise directement rclone.

Par défaut un conflit interrompt le composant. `--extract` permet de comparer dans un nouveau dossier privé. Pour appliquer un remplacement choisi, `--replace` conserve la version précédente sous le chemin affiché. Les composants déjà terminés restent en place si un composant suivant échoue. Fermer Firefox, Thunderbird ou Calibre avant de sauvegarder ou de remplacer leur profil.

```bash
bash save.sh --dry-run alacritty tmux firefox
bash save.sh alacritty tmux
bash bootstrap.sh --extract ~/Apercu-terminal alacritty tmux
bash bootstrap.sh --replace alacritty tmux
bash save.sh --bw-password firefox
bash bootstrap.sh --extract ~/Apercu-Firefox firefox
```

## Choix propres à cette installation

- `zoom` reprend les trois lanceurs et uniquement le centrage et le pas de zoom de KWin. Les lanceurs peuvent ensuite être épinglés dans la barre des tâches. `mpv-scripts` reprend uosc, autoresume, ontop-on-play et inhibit-idle.
- `onedrive` remet l’unité **utilisateur** et l’active pour la prochaine session graphique. Restaurer `rclone` pour les identifiants. `nas` archive les quatre unités systemd de montage à la demande et les extrait pour inspection. Les identifiants Samba restent dans la note **Samba Credentials**. Les unités destinées à une installation neuve doivent être vérifiées et installées séparément.
- **Disque Windows local** — `bash bootstrap.sh --dry-run windows` identifie une partition NTFS montée contenant Windows et affiche son UUID et la ligne prévue. `bash bootstrap.sh windows` ajoute uniquement cette entrée à `/etc/fstab` après validation, avec une copie de la version précédente. Pour une partition démontée ou plusieurs installations, préciser `--windows-device /dev/…`. Au prochain démarrage, systemd monte le volume au premier accès à `/run/media/<utilisateur>/<UUID>`. Le montage actuel reste utilisable pendant la session.
- `gtk-gruvbox` sauvegarde le thème GTK 3 installé dans le dossier utilisateur. Sa restauration depuis Restic l’active via Plasma. Faire une première sauvegarde des nouveaux composants Restic avant la réinstallation. `qwerty-fr` remet le réglage de la session KDE et nécessite la disposition fournie par le paquet `xkb-qwerty-fr`.
- `--install` ajoute les paquets disponibles indiqués dans le plan avec confirmation de pacman. Les applications distribuées séparément, notamment Calibre et LG Buddy, conservent leur procédure d’installation propre. Le mode normal restaure la configuration.
- Les modules historiques dans `parts/` et `savesecrets.sh` sont indépendants du nouveau catalogue. La restauration du DNS et des bureaux virtuels reste manuelle. Ils ne lancent ni mise à niveau globale, ni publication Git, ni initialisation, déverrouillage forcé ou purge du dépôt Restic.
