#!/usr/bin/env bash
set -eu
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if [[ ! -O $repo || ! -e $repo/.git || ! -f $repo/lib/components.py ]]; then
    repo=${DOTFILES_DIR:-"$HOME/.dotfiles"}
fi
exec python3 -B "$repo/lib/components.py" save "$@"
