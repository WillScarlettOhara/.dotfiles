#!/bin/bash
# parts/15-lg-buddy.sh — LG Buddy (TV WebOS utilisée comme moniteur)
#
# Installé aussi sous KDE : l'amont (github.com/Staphylococcus/LG_Buddy) prend
# en charge GNOME *et* KDE Plasma Wayland — surveillance d'activité native,
# inhibition de veille intégrée à PowerDevil/KWin, script KWin posé dans
# /usr/lib/kwin et unité utilisateur LG_Buddy_kwin.service. Le garde-fou
# « GNOME uniquement » de l'ancienne version privait donc Plasma d'un logiciel
# qu'il supporte ; seules les autres sessions sont limitées, on ne les
# installe pas.
#
# L'installation passe par le bundle de release (lg-buddy-*-musl.tar.gz) et non
# plus par un clone du dépôt : install.sh s'attend à des binaires déjà
# construits (« --runtime-binary defaults to ./lg-buddy »), que seul le bundle
# fournit (lg-buddy, docs/lg-buddy-gui-*, systemd/*.service, uninstall.sh). Le
# dépôt git ne contient que les sources Rust.
#
# --headless fait tourner le setup dans le terminal (autorisation par sudo, pas
# pkexec) ; avec ~/.config/lg-buddy/config.env déjà présent, l'installeur
# reprend la TV appairée et les préférences sauvegardées.

if [ "${IS_GNOME:-false}" != true ] && [ "${IS_KDE:-false}" != true ]; then
  return 0
fi

echo ""
echo "📺 Installation de LG Buddy..."

if command -v lg-buddy >/dev/null 2>&1; then
  echo "  ✅ LG Buddy déjà installé ($(command -v lg-buddy))."
  echo "     Monter de version : cd $HOME/.cache/dotfiles-build/lg-buddy && ./install.sh --upgrade"
  return 0
fi

BUILD_DIR="${LGBUDDY_BUILD_DIR:-$HOME/.cache/dotfiles-build/lg-buddy}"
ARCH="$(uname -m)"
case "$ARCH" in
  x86_64) asset_pattern='musl.tar.gz' ;;
  aarch64) asset_pattern='arm64-unknown-linux-musl.tar.gz' ;;
  *) echo "  ⚠️  Architecture non packagée par LG Buddy : $ARCH"; return 0 ;;
esac

mkdir -p "$BUILD_DIR"

api='https://api.github.com/repos/Staphylococcus/LG_Buddy/releases/latest'
url="$(timeout 25 curl -fsSL "$api" 2>/dev/null \
  | tr ',' '\n' | grep -o 'https://[^"]*'"$asset_pattern" | head -1)"
if [ -z "$url" ]; then
  # Repli épinglé si l'API GitHub est muette (rate limit, réseau).
  url="https://github.com/Staphylococcus/LG_Buddy/releases/download/v2.1.1/lg-buddy-2.1.1-x86_64-unknown-linux-musl.tar.gz"
  echo "  ℹ️  API GitHub indisponible, repli sur la release épinglée v2.1.1."
fi
tarball="$BUILD_DIR/$(basename "$url")"

if [ ! -f "$tarball" ]; then
  echo "  📥 $(basename "$url")"
  if command -v aria2c >/dev/null 2>&1; then
    aria2c -c -x 8 -s 8 -d "$BUILD_DIR" "$url" || { echo "  ⚠️  Téléchargement interrompu."; return 0; }
  else
    wget -c --timeout=30 --tries=3 --progress=dot:mega -P "$BUILD_DIR" "$url" \
      || { echo "  ⚠️  Téléchargement interrompu." ; return 0; }
  fi
fi

# Contrôle d'intégrité quand la liste de sommes est joignable.
tag="$(printf '%s\n' "$url" | sed -n 's#.*/download/\([^/]*\)/.*#\1#p')"
sums=""
if [ -n "$tag" ]; then
  sums="$(timeout 25 curl -fsSL "https://github.com/Staphylococcus/LG_Buddy/releases/download/$tag/sha256sums.txt" 2>/dev/null || true)"
fi
if [ -n "$sums" ]; then
  want="$(printf '%s\n' "$sums" | awk -v f="$(basename "$tarball")" '$2 ~ f {print $1; exit}')"
  if [ -n "$want" ]; then
    got="$(sha256sum "$tarball" | awk '{print $1}')"
    if [ "$want" != "$got" ]; then
      echo "  ❌ Somme SHA-256 incorrecte, téléchargement repris."
      rm -f "$tarball"
      return 0
    fi
    echo "  ✅ Somme SHA-256 vérifiée."
  fi
fi

releasedir="$BUILD_DIR/$(tar tzf "$tarball" 2>/dev/null | head -1 | cut -d/ -f1)"
if [ ! -d "$releasedir" ]; then
  tar xzf "$tarball" -C "$BUILD_DIR" || { echo "  ⚠️  Extraction impossible."; return 0; }
fi

# Migration 1.x -> 2.x du profil TV. Une config.env reprise de la sauvegarde
# n'a pas de clé de plateforme : LG Buddy l'interprète comme l'ancien profil
# « bscpylgtv », retiré en v2, et le setup refuse d'avancer
# (« retired bscpylgtv TV profile requires daemon startup conversion »). Or le
# convertisseur s'exécute au démarrage du démon screen, et en --headless ce
# démon n'est installé qu'à la fin du setup : blocage circulaire. La conversion
# documentée écrit simplement lg_webos dans cette clé, sans contacter ni
# appairer la TV, et conserve .aiopylgtv.sqlite. Les identifiants natifs
# webOS, eux, n'étaient pas sauvegardés : une demande d'appairage sera
# présentée sur l'écran au premier usage.
LGBUDDY_CONFIG="$HOME/.config/lg-buddy/config.env"
if [ -f "$LGBUDDY_CONFIG" ]; then
  if grep -qE '^(tvs_primary_platform=bscpylgtv|screen_backend=swayidle)$' "$LGBUDDY_CONFIG" \
     || ! grep -q '^tvs_primary_platform=' "$LGBUDDY_CONFIG"; then
    cp -p "$LGBUDDY_CONFIG" "$LGBUDDY_CONFIG.bak-$(date +%Y%m%d-%H%M%S)"
    sed -i -e 's/^tvs_primary_platform=bscpylgtv.*$/tvs_primary_platform=lg_webos/' \
           -e 's/^screen_backend=swayidle$/screen_backend=auto/' "$LGBUDDY_CONFIG"
    grep -q '^tvs_primary_platform=' "$LGBUDDY_CONFIG" \
      || printf 'tvs_primary_platform=lg_webos\n' >> "$LGBUDDY_CONFIG"
    echo "  🔧 Profil TV migré 1.x -> 2.x (plateforme lg_webos) ; original gardé en .bak-*."
  fi
fi

if ! (cd "$releasedir" && ./install.sh --headless); then
  echo "  ⚠️  Installation LG Buddy en échec (setup interrompu)."
  echo "     Reprendre plus tard : cd $releasedir && ./install.sh --headless, puis « lg-buddy setup »."
  return 0
fi

echo "  ✅ LG Buddy installé. Unités concernées :"
systemctl --user list-unit-files 'LG_Buddy*' --no-legend 2>/dev/null | sed 's/^/     /'
echo "     (TV appairée reprise depuis ~/.config/lg-buddy/config.env)"
