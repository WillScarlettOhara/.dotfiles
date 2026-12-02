#!/usr/bin/env bash
# Depuis le clone ou comme fichier téléchargé sur une installation neuve.
set -eu
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if [[ ! -O $repo || ! -e $repo/.git || ! -f $repo/lib/components.py ]]; then
    repo=${DOTFILES_DIR:-"$HOME/.dotfiles"}
    if [[ ! -f $repo/lib/components.py ]]; then
        if [[ -e $repo || -L $repo ]]; then
            echo "Ce clone ne contient pas la version sélective : $repo" >&2
            exit 1
        fi
        git clone -- https://github.com/WillScarlettOhara/.dotfiles.git "$repo"
    fi
fi
exec python3 -B "$repo/lib/components.py" restore "$@"
